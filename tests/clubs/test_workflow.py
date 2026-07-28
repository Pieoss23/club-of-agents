from __future__ import annotations

import json
import subprocess
from pathlib import Path

from clubs import runtime, tasks, workflow
from clubs.initializer import initialize_club
from clubs.missions import create_mission

from conftest import make_init_answers as answers


def _setup_club_with_mission(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    create_mission(tmp_path, title="Add greet()", description="Add a greet(name) function with tests.")


def test_eligible_assignee_skips_busy_agents(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    agents = runtime.load_agents(tmp_path)
    assert workflow.eligible_assignee(tmp_path, agents) == "developer"
    runtime.write_state(tmp_path, "developer", current_task_id="TASK-001")
    assert workflow.eligible_assignee(tmp_path, agents) is None


def test_decompose_mission_creates_task_and_activates_mission(tmp_path: Path) -> None:
    _setup_club_with_mission(tmp_path)
    mission_path = tmp_path / ".clubs/missions/MISSION-001.json"
    mission = json.loads(mission_path.read_text(encoding="utf-8"))
    task = workflow.decompose_mission(tmp_path, "planner", mission_path, mission, title="Add greet()", objective="Add a greet(name) function with tests.")
    assert task["id"] == "TASK-001"
    assert (tmp_path / "tasks/backlog/TASK-001.json").is_file()
    updated_mission = json.loads(mission_path.read_text(encoding="utf-8"))
    assert updated_mission["status"] == "active"
    assert updated_mission["tasks"] == ["TASK-001"]


def test_assign_task_moves_backlog_to_active_and_writes_assignee_state(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    moved = workflow.assign_task(tmp_path, "coordinator", task, "developer", "developer")
    assert moved == tmp_path / "tasks/active/TASK-001.json"
    assert not (tmp_path / "tasks/backlog/TASK-001.json").exists()
    state = runtime.read_state(tmp_path, "developer")
    assert state.status == "assigned"
    assert state.current_task_id == "TASK-001"


def test_assign_task_returns_none_when_source_already_gone(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    tasks.move_task(tmp_path, task["id"], from_stage="backlog", to_stage="active")
    assert workflow.assign_task(tmp_path, "coordinator", task, "developer", "developer") is None


def test_submit_for_review_moves_active_to_review(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    tasks.move_task(tmp_path, task["id"], from_stage="backlog", to_stage="active")
    moved = workflow.submit_for_review(tmp_path, "developer", task)
    assert moved == tmp_path / "tasks/review/TASK-001.json"


def test_approve_review_sets_flag_without_moving_file(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    tasks.move_task(tmp_path, task["id"], from_stage="backlog", to_stage="review")
    workflow.approve_review(tmp_path, "reviewer", task)
    assert (tmp_path / "tasks/review/TASK-001.json").is_file()
    saved = tasks.load_task(tmp_path / "tasks/review/TASK-001.json")
    assert saved["review_approved"] is True


def test_reject_review_moves_review_to_active_with_owner_state_updated(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    workflow.assign_task(tmp_path, "coordinator", task, "developer", "developer")
    tasks.move_task(tmp_path, task["id"], from_stage="active", to_stage="review")

    moved = workflow.reject_review(tmp_path, "reviewer", task, ["Missing tests."])

    assert moved == tmp_path / "tasks/active/TASK-001.json"
    assert not (tmp_path / "tasks/review/TASK-001.json").exists()
    saved = tasks.load_task(moved)
    assert saved["review_approved"] is False
    assert any("Missing tests." in note for note in saved["notes"])
    state = runtime.read_state(tmp_path, "developer")
    assert state.status == "assigned"
    assert state.current_task_id == task["id"]


def test_reject_review_without_findings_adds_generic_note(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    workflow.assign_task(tmp_path, "coordinator", task, "developer", "developer")
    tasks.move_task(tmp_path, task["id"], from_stage="active", to_stage="review")

    workflow.reject_review(tmp_path, "reviewer", task, [])

    saved = tasks.load_task(tmp_path / "tasks/active/TASK-001.json")
    assert "Review rejected: changes requested." in saved["notes"]


def test_reject_review_returns_none_when_source_already_gone(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    workflow.assign_task(tmp_path, "coordinator", task, "developer", "developer")
    tasks.move_task(tmp_path, task["id"], from_stage="active", to_stage="review")
    tasks.move_task(tmp_path, task["id"], from_stage="review", to_stage="active")  # simulate already moved
    assert workflow.reject_review(tmp_path, "reviewer", task, ["x"]) is None


def test_integrate_moves_review_to_done(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    tasks.move_task(tmp_path, task["id"], from_stage="backlog", to_stage="review")
    moved = workflow.integrate(tmp_path, "coordinator", task)
    assert moved == tmp_path / "tasks/done/TASK-001.json"
    saved = tasks.load_task(moved)
    assert saved["status"] == "done"


def test_integrate_returns_none_when_source_already_gone(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    tasks.move_task(tmp_path, task["id"], from_stage="backlog", to_stage="review")
    tasks.move_task(tmp_path, task["id"], from_stage="review", to_stage="done")
    assert workflow.integrate(tmp_path, "coordinator", task) is None


def test_assign_task_creates_real_worktree_when_root_is_a_git_repo(git_repo: Path) -> None:
    initialize_club(answers(git_repo))
    task = tasks.create_task(git_repo, mission_id="MISSION-001", title="Add greet()", objective="Do something useful.")
    workflow.assign_task(git_repo, "coordinator", task, "developer", "developer")

    assert task["owner"]["branch"] == "agent/developer/TASK-001-add-greet"
    worktree_path = Path(task["owner"]["worktree"])
    assert worktree_path != git_repo
    assert worktree_path.is_dir()


def test_submit_for_review_blocks_when_path_policy_violated(git_repo: Path) -> None:
    initialize_club(answers(git_repo))
    task = tasks.create_task(git_repo, mission_id="MISSION-001", title="Add greet()", objective="Do something useful.")
    task["allowed_paths"] = ["docs/**"]
    workflow.assign_task(git_repo, "coordinator", task, "developer", "developer")

    worktree = Path(task["owner"]["worktree"])
    (worktree / "out_of_scope.py").write_text("x = 1\n", encoding="utf-8")

    moved = workflow.submit_for_review(git_repo, "developer", task)

    assert moved is None
    assert (git_repo / "tasks/active" / f"{task['id']}.json").is_file()
    assert not (git_repo / "tasks/review" / f"{task['id']}.json").exists()
    saved = tasks.load_task(git_repo / "tasks/active" / f"{task['id']}.json")
    assert any("out_of_scope.py" in note for note in saved["notes"])


def _assign_and_move_to_review(root: Path) -> dict:
    task = tasks.create_task(root, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    workflow.assign_task(root, "coordinator", task, "developer", "developer")
    tasks.move_task(root, task["id"], from_stage="active", to_stage="review")
    return task


def test_finalize_review_rejects_immediately_without_running_tests_when_not_approved(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = _assign_and_move_to_review(tmp_path)
    calls = []
    workflow.finalize_review(tmp_path, "reviewer", task, approved=False, findings=["bad"], run=lambda *a, **k: calls.append(a))

    assert calls == []
    saved = tasks.load_task(tmp_path / "tasks/active" / f"{task['id']}.json")
    assert saved["review_approved"] is False
    assert any("bad" in note for note in saved["notes"])


def test_finalize_review_approves_without_verification_commands(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = _assign_and_move_to_review(tmp_path)

    moved = workflow.finalize_review(tmp_path, "reviewer", task, approved=True, evidence="claude review: approved")

    assert moved == tmp_path / "tasks/review" / f"{task['id']}.json"
    saved = tasks.load_task(moved)
    assert saved["review_approved"] is True
    assert all(c["verified"] for c in saved["acceptance_criteria"])
    assert saved["acceptance_criteria"][0]["evidence"] == "claude review: approved"
    assert saved["audit"]["test_log"] is None


def test_finalize_review_ignores_free_text_required_tests(git_repo: Path) -> None:
    """required_tests is documentation only -- unlike verification_commands, it must
    never be executed (existing tasks use it for human-readable descriptions, e.g.
    "Integration test for GET /health", which isn't a runnable command). Uses a real
    worktree so the only reason `run` could stay uncalled is the field being ignored,
    not the no-worktree short-circuit that skips execution regardless of field name."""
    initialize_club(answers(git_repo))
    task = tasks.create_task(git_repo, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    task["required_tests"] = ["Integration test for GET /health"]
    workflow.assign_task(git_repo, "coordinator", task, "developer", "developer")
    tasks.move_task(git_repo, task["id"], from_stage="active", to_stage="review")
    calls = []

    moved = workflow.finalize_review(git_repo, "reviewer", task, approved=True, run=lambda *a, **k: calls.append(a))

    assert calls == []
    saved = tasks.load_task(moved)
    assert saved["review_approved"] is True


def test_finalize_review_runs_verification_commands_and_approves_when_they_pass(git_repo: Path) -> None:
    initialize_club(answers(git_repo))
    task = tasks.create_task(git_repo, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    task["verification_commands"] = ["pytest -q"]
    workflow.assign_task(git_repo, "coordinator", task, "developer", "developer")
    tasks.move_task(git_repo, task["id"], from_stage="active", to_stage="review")

    def run(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, stdout="1 passed", stderr="")

    moved = workflow.finalize_review(git_repo, "reviewer", task, approved=True, run=run)

    saved = tasks.load_task(moved)
    assert saved["review_approved"] is True
    assert "independently verified" in saved["acceptance_criteria"][0]["evidence"]
    assert saved["audit"]["test_log"] is not None
    log_path = git_repo / saved["audit"]["test_log"]
    assert log_path.is_file()
    assert "1 passed" in log_path.read_text(encoding="utf-8")


def test_finalize_review_overrides_llm_approval_when_verification_commands_fail(git_repo: Path) -> None:
    initialize_club(answers(git_repo))
    task = tasks.create_task(git_repo, mission_id="MISSION-001", title="A task", objective="Do something useful.")
    task["verification_commands"] = ["pytest -q"]
    workflow.assign_task(git_repo, "coordinator", task, "developer", "developer")
    tasks.move_task(git_repo, task["id"], from_stage="active", to_stage="review")

    def run(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="1 failed")

    moved = workflow.finalize_review(git_repo, "reviewer", task, approved=True, run=run)

    assert moved == git_repo / "tasks/active" / f"{task['id']}.json"
    saved = tasks.load_task(moved)
    assert saved["review_approved"] is False
    assert any("Independent verification failed" in note for note in saved["notes"])
    assert not any(c["verified"] for c in saved["acceptance_criteria"])


def test_assign_task_falls_back_to_placeholder_when_not_a_git_repo(tmp_path: Path) -> None:
    initialize_club(answers(tmp_path))
    task = tasks.create_task(tmp_path, mission_id="MISSION-001", title="Add greet()", objective="Do something useful.")
    workflow.assign_task(tmp_path, "coordinator", task, "developer", "developer")

    assert task["owner"]["branch"] == "unavailable-not-a-git-worktree"
    assert task["owner"]["worktree"] == str(tmp_path)
