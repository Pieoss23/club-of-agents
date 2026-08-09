"""Condition A: drives the real `club` CLI internals programmatically -- the actual
deterministic control plane, not a simplified stand-in for it. Every mechanism used
here (worktree isolation, task schema, path policy, finalize_review) is exactly what
`club agent start` runs interactively; this just scripts the same poll-tick loop with
a budget instead of a `while True`.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Callable

from clubs import git_ops, patterns, runtime, tasks, workflow
from clubs.adapters.base import Provider
from clubs.adapters.claude import ClaudeProvider
from clubs.adapters.codex import CodexProvider
from clubs.adapters.dummy import DummyProvider
from clubs.initializer import InitAnswers, initialize_club
from clubs.missions import create_mission

from experiments.gitutil import run_git, setup_scratch_repo
from experiments.result import ConditionResult
from experiments.tasks.base import Task


def build_provider(provider_type: str, timeout: int, *, run: Callable[..., subprocess.CompletedProcess] | None = None) -> Provider:
    if provider_type == "dummy":
        return DummyProvider(work_seconds=0.0)
    kwargs = {"timeout": timeout}
    if run is not None:
        kwargs["run"] = run
    if provider_type == "claude":
        return ClaudeProvider(**kwargs)
    if provider_type == "codex":
        return CodexProvider(**kwargs)
    raise ValueError(f"club_condition only supports dummy/claude/codex, got {provider_type!r}")


def _count_events(root: Path, *event_types: str) -> int:
    events_path = root / ".clubs/runtime/events/events.jsonl"
    if not events_path.is_file():
        return 0
    count = 0
    for line in events_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") in event_types:
            count += 1
    return count


def _changed_paths_vs_main(root: Path, branch: str) -> set[str]:
    result = run_git(root, "diff", "--name-only", f"main..{branch}")
    return {line for line in result.stdout.splitlines() if line}


def _merge_branches(root: Path, branches: list[str], task_id: str) -> tuple[Path | None, str | None]:
    """Merge every branch into one fresh integration worktree off main.
    Returns (merged_worktree_path, None) on success, or (None, conflict_reason)."""
    try:
        info = git_ops.create_worktree(root, role="integration", task_id=task_id, task_title="merge", base_branch="main")
    except git_ops.GitError as error:
        return None, f"could not create integration worktree: {error}"

    for branch in branches:
        result = run_git(info.path, "merge", "--no-edit", branch)
        if result.returncode != 0:
            run_git(info.path, "merge", "--abort")
            return None, f"merge conflict bringing in branch '{branch}': {result.stdout[-500:]}"
    return info.path, None


def run_club_condition(
    task: Task, workdir: Path, starter_repo: Path, *,
    provider_type: str = "dummy", provider_timeout: int = 600, max_rounds: int = 20,
    run: Callable[..., subprocess.CompletedProcess] | None = None,
) -> ConditionResult:
    workdir.mkdir(parents=True, exist_ok=True)
    setup_scratch_repo(workdir, starter_repo)

    worker_count = len(task.objectives)
    agents = patterns.master_workers(worker_count)
    initialize_club(InitAnswers(
        club_name=f"harness-{task.id}", repository_root=workdir, main_branch="main",
        workflow_pattern=patterns.MASTER_WORKERS, agents=agents,
    ))

    for index, objective in enumerate(task.objectives, start=1):
        create_mission(workdir, title=f"{task.id}-{index}", description=objective)

    provider = build_provider(provider_type, provider_timeout, run=run)
    worker_ids = [f"worker-{i}" for i in range(1, worker_count + 1)]

    rounds_used = 0
    for round_index in range(1, max_rounds + 1):
        rounds_used = round_index
        runtime.run_agent_tick(workdir, "master", provider)
        for worker_id in worker_ids:
            runtime.run_agent_tick(workdir, worker_id, provider)
        if len(tasks.list_tasks(workdir, "done")) >= worker_count:
            break

    done_tasks = tasks.list_tasks(workdir, "done")
    conflict_count = _count_events(workdir, "path_policy.violation", "task.submission_blocked", "review.rejected")

    if len(done_tasks) < worker_count:
        return ConditionResult(
            success=False, evidence=f"round budget exhausted after {rounds_used} rounds; {len(done_tasks)} of {worker_count} tasks reached done",
            rounds_used=rounds_used, conflict_count=conflict_count, duplication_count=0, work_dir=workdir,
        )

    branches = [done["owner"]["branch"] for done in done_tasks]
    per_branch_paths = [_changed_paths_vs_main(workdir, branch) for branch in branches]
    touch_counts: dict[str, int] = {}
    for paths in per_branch_paths:
        for path in paths:
            touch_counts[path] = touch_counts.get(path, 0) + 1
    duplication_count = sum(1 for count in touch_counts.values() if count > 1)

    if worker_count == 1:
        check_dir = workflow.real_worktree(workdir, done_tasks[0])
        if check_dir is None:
            return ConditionResult(
                success=False, evidence="task reached done with no real worktree to check",
                rounds_used=rounds_used, conflict_count=conflict_count, duplication_count=duplication_count, work_dir=workdir,
            )
    else:
        check_dir, conflict_reason = _merge_branches(workdir, branches, task.id)
        if check_dir is None:
            return ConditionResult(
                success=False, evidence=conflict_reason or "merge failed",
                rounds_used=rounds_used, conflict_count=conflict_count, duplication_count=duplication_count, work_dir=workdir,
            )

    passed, evidence = task.check(check_dir)
    return ConditionResult(
        success=passed, evidence=evidence, rounds_used=rounds_used,
        conflict_count=conflict_count, duplication_count=duplication_count, work_dir=workdir,
    )
