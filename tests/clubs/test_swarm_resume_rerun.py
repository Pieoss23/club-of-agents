from __future__ import annotations

import json
from pathlib import Path

import pytest

from clubs.swarm import SwarmCancelled, SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend

REJECTED = json.dumps({"accepted": False, "score": 0.1, "findings": ["Weak"], "rationale": "Reject."})


def _engine(tmp_path: Path, responses, **policy) -> tuple[SwarmEngine, FakeBackend]:
    backend = FakeBackend(responses)
    return SwarmEngine(
        tmp_path, InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0, **policy),
    ), backend


def _run_dir(tmp_path: Path) -> Path:
    return next((tmp_path / ".clubs/swarm/runs").iterdir())


def _events(run_dir: Path) -> list[dict]:
    return [json.loads(l) for l in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def test_ctrl_c_during_evaluation_is_resumable(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", KeyboardInterrupt()])
    with pytest.raises(SwarmCancelled):
        engine.run("Analyze architecture")
    resumed, backend = _engine(tmp_path, ["Redone", ACCEPTED, "Refined", ACCEPTED, "Final"])
    assert resumed.resume(_run_dir(tmp_path).name).final_answer == "Final"
    assert len(backend.prompts) == 5


def test_crash_on_retry_iteration_with_stale_evaluation_reruns_the_task(tmp_path: Path) -> None:
    # iteration 1 rejected; iteration 2 result overwrites result.json, then evaluation inference dies.
    engine, _ = _engine(
        tmp_path, [PLAN, "Weak", REJECTED, "Better", RuntimeError("offline")], max_task_iterations=2,
    )
    with pytest.raises(SwarmError, match="offline"):
        engine.run("Analyze architecture")
    run_dir = _run_dir(tmp_path)
    assert json.loads((run_dir / "tasks/T1/result.json").read_text(encoding="utf-8"))["content"] == "Better"
    resumed, _ = _engine(tmp_path, ["Redone", ACCEPTED, "Refined", ACCEPTED, "Final"], max_task_iterations=2)
    result = resumed.resume(run_dir.name)
    assert result.results[0].content == "Redone" and result.results[0].iteration == 1
    superseded = sorted(p.name for p in (run_dir / "tasks/T1/superseded").iterdir())
    assert superseded == ["001-evaluation.json", "001-result.json"]


def test_task_rejected_after_all_iterations_is_rerun_with_fresh_budget(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Weak", REJECTED], max_task_iterations=1)
    with pytest.raises(SwarmError, match="was rejected"):
        engine.run("Analyze architecture")
    resumed, backend = _engine(
        tmp_path, ["Good now", ACCEPTED, "Refined", ACCEPTED, "Final"], max_task_iterations=1,
    )
    assert resumed.resume(_run_dir(tmp_path).name).final_answer == "Final"
    reasons = [e["reason"] for e in _events(_run_dir(tmp_path)) if e["type"] == "task.invalidated"]
    assert reasons == ["evaluation was rejected by kernel policy"]


def test_tasks_after_a_rerun_task_are_invalidated_and_rerun(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, RuntimeError("synthesis offline")])
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = _run_dir(tmp_path)
    (run_dir / "tasks/T1/evaluation.json").unlink()  # T1 loses its evaluation; T2 was accepted against old T1
    resumed, backend = _engine(
        tmp_path, ["New T1", ACCEPTED, "New T2", ACCEPTED, "Final"],
    )
    result = resumed.resume(run_dir.name)
    assert [r.content for r in result.results] == ["New T1", "New T2"]
    invalidated = {e["task_id"]: e["reason"] for e in _events(run_dir) if e["type"] == "task.invalidated"}
    assert set(invalidated) == {"T1", "T2"} and "upstream task T1" in invalidated["T2"]
    assert "Initial" not in backend.prompts[2]  # T2's new prompt must not carry the superseded T1 result


def test_unstarted_tasks_produce_no_invalidation_events(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("offline")])
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    resumed, _ = _engine(tmp_path, ["Refined", ACCEPTED, "Final"])
    resumed.resume(_run_dir(tmp_path).name)
    assert not [e for e in _events(_run_dir(tmp_path)) if e["type"] == "task.invalidated"]


def test_corruption_signals_still_fail_closed(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("offline")])
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = _run_dir(tmp_path)
    (run_dir / "tasks/T1/result.json").write_text("{not json", encoding="utf-8")
    resumed, backend = _engine(tmp_path, [])
    before = (run_dir / "events.jsonl").read_bytes()
    with pytest.raises(SwarmError, match="invalid persisted state"):
        resumed.resume(run_dir.name)
    assert backend.prompts == [] and (run_dir / "events.jsonl").read_bytes() == before
    assert not (run_dir / "tasks/T1/superseded").exists()


# ---- TASK-035: archive numbering and audit ordering ------------------------------------------------------------
def _store_with_task_files(tmp_path: Path):
    from clubs.swarm.storage import RunStore

    store = RunStore(tmp_path)
    task_dir = store.path / "tasks/T1"
    task_dir.mkdir(parents=True)
    return store, task_dir


def test_archive_never_overwrites_after_numbering_gaps(tmp_path: Path) -> None:
    store, task_dir = _store_with_task_files(tmp_path)
    archive = task_dir / "superseded"
    archive.mkdir()
    (archive / "002-result.json").write_text("keep-result", encoding="utf-8")  # count+1 would also be 002
    (archive / "005-evaluation.json").write_text("keep-eval", encoding="utf-8")
    (task_dir / "result.json").write_text("new-result", encoding="utf-8")
    (task_dir / "evaluation.json").write_text("new-eval", encoding="utf-8")

    archived = store.archive_task_artifacts("T1")

    assert archived == ["superseded/006-result.json", "superseded/006-evaluation.json"]
    assert (archive / "002-result.json").read_text(encoding="utf-8") == "keep-result"
    assert (archive / "005-evaluation.json").read_text(encoding="utf-8") == "keep-eval"
    assert (archive / "006-result.json").read_text(encoding="utf-8") == "new-result"
    assert not (task_dir / "result.json").exists() and not (task_dir / "evaluation.json").exists()


def test_fresh_archive_plan_skips_numbers_already_taken(tmp_path: Path) -> None:
    store, task_dir = _store_with_task_files(tmp_path)
    (task_dir / "result.json").write_text("new", encoding="utf-8")
    moves = store.prepare_archive("T1")
    moves[0][1].parent.mkdir(parents=True)
    moves[0][1].write_text("evidence", encoding="utf-8")
    assert store.prepare_archive("T1")[0][1].name == "002-result.json"  # a fresh plan skips the taken number


def test_invalidation_event_is_durable_before_files_move(tmp_path: Path, monkeypatch) -> None:
    from clubs.swarm.storage import RunStore

    engine, _ = _engine(tmp_path, [PLAN, "Initial result", RuntimeError("evaluation offline")])
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = _run_dir(tmp_path)

    def crash(self, moves) -> None:
        raise RuntimeError("crash before files move")

    monkeypatch.setattr(RunStore, "apply_archive", crash)
    resumed, _ = _engine(tmp_path, [])
    with pytest.raises(SwarmError, match="crash before files move"):
        resumed.resume(run_dir.name)
    invalidated = [e for e in _events(run_dir) if e["type"] == "task.invalidated"]
    assert len(invalidated) == 1 and invalidated[0]["archived"] == ["superseded/001-result.json"]
    assert (run_dir / "tasks/T1/result.json").is_file()  # nothing was lost

    monkeypatch.undo()
    final, _ = _engine(tmp_path, ["Redone", ACCEPTED, "Refined", ACCEPTED, "Final"])
    assert final.resume(run_dir.name).final_answer == "Final"
    assert (run_dir / "tasks/T1/superseded/001-result.json").is_file()
    assert len([e for e in _events(run_dir) if e["type"] == "task.invalidated"]) == 2  # honest duplicate
