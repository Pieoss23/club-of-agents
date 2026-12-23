from __future__ import annotations

import json
from dataclasses import dataclass, field

import pytest

from typer.testing import CliRunner

from clubs.cli import app
from clubs.initializer import InitAnswers, initialize_club
from clubs.swarm import SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.models import RunManifest, SwarmPolicy
from clubs.swarm.storage import RunStore

from test_swarm_engine import ACCEPTED, PLAN


runner = CliRunner()


@pytest.fixture(autouse=True)
def _provider_is_healthy(monkeypatch) -> None:
    """CLI tests must never touch the network; preflight is covered in test_swarm_health.py."""
    from clubs.swarm.health import HealthCheck, HealthReport

    monkeypatch.setattr(
        "clubs.cli.check_provider",
        lambda base_url, model, **kwargs: HealthReport(base_url, model, [HealthCheck("endpoint", True, "fake")]),
    )


@dataclass
class FakeOllamaBackend:
    model: str
    base_url: str = "http://fake/v1"
    timeout: int = 10
    provider_name: str = "ollama"
    responses: list[object] = field(default_factory=lambda: [
        PLAN, "Architecture assessment", ACCEPTED,
        "Reviewed recommendations", ACCEPTED, "Final CLI synthesis",
    ])

    def complete(self, prompt: str, *, timeout_seconds: int) -> str:
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return str(response)


def test_swarm_run_command_uses_simulated_backend_and_prints_artifact_path(tmp_path, monkeypatch) -> None:
    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    monkeypatch.setattr("clubs.cli.OllamaBackend", FakeOllamaBackend)

    result = runner.invoke(
        app,
        ["swarm", "run", "Analyze architecture", "--path", str(tmp_path), "--model", "fake-model"],
    )

    assert result.exit_code == 0, result.output
    assert "Final CLI synthesis" in result.output
    assert "Artifacts:" in result.output
    assert len(list((tmp_path / ".clubs/swarm/runs").iterdir())) == 1


def test_swarm_run_requires_valid_club(tmp_path) -> None:
    result = runner.invoke(app, ["swarm", "run", "Analyze architecture", "--path", str(tmp_path)])
    assert result.exit_code == 1
    assert "No club configuration found" in result.output


def test_swarm_inspection_commands_are_read_only(tmp_path, monkeypatch) -> None:
    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    monkeypatch.setattr("clubs.cli.OllamaBackend", FakeOllamaBackend)
    run_result = runner.invoke(
        app, ["swarm", "run", "Analyze architecture", "--path", str(tmp_path), "--model", "fake-model"],
    )
    assert run_result.exit_code == 0, run_result.output
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    before = {path.relative_to(run_dir): path.read_bytes() for path in run_dir.rglob("*") if path.is_file()}

    listed = runner.invoke(app, ["swarm", "list", "--path", str(tmp_path)])
    shown = runner.invoke(app, ["swarm", "show", run_dir.name, "--path", str(tmp_path)])
    events = runner.invoke(app, ["swarm", "events", run_dir.name, "--type", "run.completed", "--path", str(tmp_path)])

    assert listed.exit_code == shown.exit_code == events.exit_code == 0
    assert run_dir.name in listed.output
    assert "fake-model" in shown.output
    assert "run.completed" in events.output
    after = {path.relative_to(run_dir): path.read_bytes() for path in run_dir.rglob("*") if path.is_file()}
    assert after == before


def test_swarm_resume_command_uses_persisted_model_and_policy(tmp_path, monkeypatch) -> None:
    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    initial_backend = FakeOllamaBackend(
        model="fake-model", responses=[PLAN, "Initial", ACCEPTED, RuntimeError("offline")],
    )
    initial_engine = SwarmEngine(
        tmp_path,
        InferenceRouter(backend=initial_backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0, inference_timeout_seconds=10),
    )
    with pytest.raises(SwarmError, match="offline"):
        initial_engine.run("Analyze architecture")
    run_id = next((tmp_path / ".clubs/swarm/runs").iterdir()).name
    resumed_backend = FakeOllamaBackend(
        model="fake-model", responses=["Refined", ACCEPTED, "Recovered final"],
    )
    monkeypatch.setattr("clubs.cli.OllamaBackend", lambda **kwargs: resumed_backend)

    result = runner.invoke(app, ["swarm", "resume", run_id, "--path", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "Recovered final" in result.output
    assert json.loads((tmp_path / ".clubs/swarm/runs" / run_id / "manifest.json").read_text(encoding="utf-8"))["status"] == "completed"


def test_swarm_show_supports_failure_before_plan(tmp_path) -> None:
    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    store = RunStore(tmp_path)
    manifest = RunManifest(
        run_id=store.run_id, mission="Planning failed", provider="ollama", model="fake-model", status="failed",
        failure="provider offline",
    )
    store.write_json("manifest.json", manifest)
    store.write_json("policy.json", SwarmPolicy())

    result = runner.invoke(app, ["swarm", "show", store.run_id, "--path", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert '"plan": null' in result.output
    assert "provider offline" in result.output
