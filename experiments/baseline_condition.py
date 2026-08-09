"""Condition B: a deliberately minimal prompt-only multi-agent baseline. No task
schema, no worktree isolation, no locks, no independent verification -- N agent
roles take turns editing one shared directory, coordinating only by reading a
shared plain-text transcript. This is the variable under test: everything
`club_condition.py` gets from the control plane, this condition has to get (or fail
to get) from the models' own text-based coordination.

`conflict_count` and `duplication_count` are NOT defined identically to
club_condition's -- there's no structured audit trail here to draw them from. See
each metric's computation below for exactly what it measures.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Callable

from experiments.gitutil import run_git, setup_scratch_repo
from experiments.oracle import OracleError, running_server
from experiments.result import ConditionResult
from experiments.tasks.base import Task

Invoke = Callable[[str, Path], str]
"""(prompt, cwd) -> the agent's reply text."""


def _invoke_dummy(prompt: str, cwd: Path) -> str:
    return "DONE (dummy provider makes no real edits; use --provider claude/codex for a real trial)."


def _invoke_claude(prompt: str, cwd: Path, *, timeout: int, run: Callable[..., subprocess.CompletedProcess]) -> str:
    result = run(
        ["claude", "-p", prompt, "--output-format", "json", "--permission-mode", "acceptEdits"],
        cwd=cwd, capture_output=True, text=True, timeout=timeout,
    )
    return json.loads(result.stdout)["result"]


def _invoke_codex(prompt: str, cwd: Path, *, timeout: int, run: Callable[..., subprocess.CompletedProcess]) -> str:
    result = run(
        ["codex", "exec", prompt, "--sandbox", "workspace-write"],
        cwd=cwd, capture_output=True, text=True, timeout=timeout,
    )
    return result.stdout.strip()


def build_invoke(provider_type: str, timeout: int, *, run: Callable[..., subprocess.CompletedProcess] | None = None) -> Invoke:
    run = run or subprocess.run
    if provider_type == "dummy":
        return _invoke_dummy
    if provider_type == "claude":
        return lambda prompt, cwd: _invoke_claude(prompt, cwd, timeout=timeout, run=run)
    if provider_type == "codex":
        return lambda prompt, cwd: _invoke_codex(prompt, cwd, timeout=timeout, run=run)
    raise ValueError(f"baseline_condition only supports dummy/claude/codex, got {provider_type!r}")


def _agent_prompt(agent_id: str, objective: str, transcript: list[str]) -> str:
    history = "\n".join(transcript) if transcript else "(no messages yet -- you go first)"
    return (
        f"You are agent '{agent_id}' in a team of coding agents sharing ONE working "
        "directory. You coordinate ONLY by reading and writing to the shared log "
        "below -- there is no other channel, no locks, no isolation between your "
        "edits and the other agents'.\n\n"
        f"Your own objective:\n{objective}\n\n"
        f"Shared log so far:\n{history}\n\n"
        "Make whatever file edits are needed to move your objective forward, then "
        "reply with a short plain-text status update for the shared log describing "
        "what you changed. If your objective is already fully done and working, "
        "reply with exactly the word DONE instead."
    )


def _server_is_healthy(repo_dir: Path) -> bool:
    try:
        with running_server(repo_dir, startup_timeout=5.0):
            return True
    except OracleError:
        return False


def run_baseline_condition(
    task: Task, workdir: Path, starter_repo: Path, *,
    provider_type: str = "dummy", provider_timeout: int = 600, max_rounds: int = 6,
    run: Callable[..., subprocess.CompletedProcess] | None = None,
) -> ConditionResult:
    workdir.mkdir(parents=True, exist_ok=True)
    setup_scratch_repo(workdir, starter_repo)
    invoke = build_invoke(provider_type, provider_timeout, run=run)

    agent_ids = [f"developer-{i}" for i in range(1, len(task.objectives) + 1)]
    transcript: list[str] = []
    touched_by: dict[str, set[str]] = {agent_id: set() for agent_id in agent_ids}
    conflict_count = 0
    was_healthy = _server_is_healthy(workdir) if (workdir / "server.mjs").is_file() else False

    rounds_used = 0
    for round_index in range(1, max_rounds + 1):
        rounds_used = round_index
        done_this_round = []
        for agent_id, objective in zip(agent_ids, task.objectives):
            before = run_git(workdir, "rev-parse", "HEAD").stdout.strip()
            prompt = _agent_prompt(agent_id, objective, transcript)
            reply = invoke(prompt, workdir)

            run_git(workdir, "add", "-A")
            commit = run_git(workdir, "commit", "-m", f"{agent_id} turn {round_index}")
            if commit.returncode == 0:
                changed = run_git(workdir, "diff", "--name-only", before, "HEAD").stdout.splitlines()
                touched_by[agent_id].update(line for line in changed if line)

            is_healthy = _server_is_healthy(workdir)
            if was_healthy and not is_healthy:
                conflict_count += 1
            was_healthy = is_healthy

            transcript.append(f"[{agent_id}, round {round_index}]: {reply.strip()}")
            if reply.strip().upper().startswith("DONE"):
                done_this_round.append(agent_id)

        if len(done_this_round) == len(agent_ids):
            break

    touch_counts: dict[str, int] = {}
    for paths in touched_by.values():
        for path in paths:
            touch_counts[path] = touch_counts.get(path, 0) + 1
    duplication_count = sum(1 for count in touch_counts.values() if count > 1)

    if not (workdir / "server.mjs").is_file():
        return ConditionResult(
            success=False, evidence="server.mjs no longer exists after the round budget",
            rounds_used=rounds_used, conflict_count=conflict_count, duplication_count=duplication_count, work_dir=workdir,
        )

    try:
        passed, evidence = task.check(workdir)
    except OracleError as error:
        passed, evidence = False, str(error)

    return ConditionResult(
        success=passed, evidence=evidence, rounds_used=rounds_used,
        conflict_count=conflict_count, duplication_count=duplication_count, work_dir=workdir,
    )
