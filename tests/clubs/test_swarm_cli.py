from __future__ import annotations

from dataclasses import dataclass, field

from typer.testing import CliRunner

from clubs.cli import app
from clubs.initializer import InitAnswers, initialize_club

from test_swarm_engine import ACCEPTED, PLAN


runner = CliRunner()


@dataclass
class FakeOllamaBackend:
    model: str
    base_url: str = "http://fake/v1"
    timeout: int = 10
    provider_name: str = "ollama"
    responses: list[str] = field(default_factory=lambda: [
        PLAN, "Architecture assessment", ACCEPTED,
        "Reviewed recommendations", ACCEPTED, "Final CLI synthesis",
    ])

    def complete(self, prompt: str, *, timeout_seconds: int) -> str:
        return self.responses.pop(0)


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
