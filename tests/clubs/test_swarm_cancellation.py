from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clubs.cli import app
from clubs.initializer import InitAnswers, initialize_club
from clubs.swarm import SwarmCancelled, SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.locking import LOCK_NAME
from clubs.swarm.repository import RunRepository
from test_swarm_cli import FakeOllamaBackend
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend

runner = CliRunner()


def _engine(tmp_path: Path, responses) -> tuple[SwarmEngine, FakeBackend]:
    backend = FakeBackend(responses)
    return SwarmEngine(
        tmp_path, InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0),
    ), backend


def _events(run_dir: Path) -> list[dict]:
    return [json.loads(l) for l in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def test_keyboard_interrupt_cancels_marks_manifest_and_releases_lock(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, KeyboardInterrupt()])
    with pytest.raises(SwarmCancelled, match="interrupted") as raised:
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    assert raised.value.run_id == run_dir.name
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "cancelled" and manifest["failure"] is None
    assert _events(run_dir)[-1]["type"] == "run.cancelled"
    assert not (run_dir / LOCK_NAME).exists()
    assert RunRepository(tmp_path).list_runs()[0].status == "cancelled"


def test_cancelled_run_resumes_without_replaying_accepted_task(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, KeyboardInterrupt()])
    with pytest.raises(SwarmCancelled):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    resumed, backend = _engine(tmp_path, ["Refined", ACCEPTED, "Final"])
    result = resumed.resume(run_dir.name)
    assert result.final_answer == "Final" and len(backend.prompts) == 3
    events = _events(run_dir)
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    assert next(e for e in events if e["type"] == "run.resumed")["prior_status"] == "cancelled"
    assert json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))["status"] == "completed"


def test_cooperative_cancel_stops_before_next_inference(tmp_path: Path) -> None:
    engine, backend = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, "never"])
    original = backend.complete

    def cancel_after_first_task_evaluation(prompt: str, *, timeout_seconds: int) -> str:
        response = original(prompt, timeout_seconds=timeout_seconds)
        if len(backend.prompts) == 3:
            engine.cancel()
        return response

    backend.complete = cancel_after_first_task_evaluation  # type: ignore[method-assign]
    with pytest.raises(SwarmCancelled, match="by request"):
        engine.run("Analyze architecture")
    assert len(backend.prompts) == 3  # no inference started after the request
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    assert _events(run_dir)[-1] == {**_events(run_dir)[-1], "type": "run.cancelled", "reason": "request"}
    assert (run_dir / "tasks/T1/evaluation.json").is_file() and not (run_dir / "tasks/T2").exists()


def test_cancel_during_resume_keeps_run_resumable(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("offline")])
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    interrupted, _ = _engine(tmp_path, [KeyboardInterrupt()])
    with pytest.raises(SwarmCancelled):
        interrupted.resume(run_dir.name)
    assert not (run_dir / LOCK_NAME).exists()
    final, backend = _engine(tmp_path, ["Refined", ACCEPTED, "Done"])
    assert final.resume(run_dir.name).final_answer == "Done"


def test_failure_is_still_failed_not_cancelled(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, RuntimeError("offline")])
    with pytest.raises(SwarmError) as raised:
        engine.run("Analyze architecture")
    assert not isinstance(raised.value, SwarmCancelled)
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    assert json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))["status"] == "failed"


def test_cli_cancel_prints_resume_hint_and_exits_130(tmp_path, monkeypatch) -> None:
    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    monkeypatch.setattr(
        "clubs.cli.OllamaBackend",
        lambda **kw: FakeOllamaBackend(model=kw["model"], responses=[PLAN, "Initial", ACCEPTED, KeyboardInterrupt()]),
    )
    result = runner.invoke(app, ["swarm", "run", "Analyze architecture", "--path", str(tmp_path), "--model", "m", "--skip-preflight"])
    run_id = next((tmp_path / ".clubs/swarm/runs").iterdir()).name
    assert result.exit_code == 130
    assert "cancelled" in result.output and f"club swarm resume {run_id}" in result.output
