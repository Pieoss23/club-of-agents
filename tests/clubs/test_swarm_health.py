from __future__ import annotations

import io
import json
import urllib.error

from typer.testing import CliRunner

from clubs.cli import app
from clubs.initializer import InitAnswers, initialize_club
from clubs.swarm.health import check_provider

runner = CliRunner()


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fetch_returning(payload, seen: list | None = None):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def fetch(request, timeout):
        if seen is not None:
            seen.append((request.full_url, request.get_method(), request.data, timeout))
        return _Response(body)

    return fetch


def _models(*ids: str) -> dict:
    return {"object": "list", "data": [{"id": i} for i in ids]}


def test_healthy_provider_reports_ok_and_is_a_single_read_only_get() -> None:
    seen: list = []
    report = check_provider("http://h:11434/v1/", "qwen3:8b", fetch=_fetch_returning(_models("qwen3:8b"), seen))
    assert report.ok and [c.name for c in report.checks] == ["endpoint", "model-list", "model"]
    assert seen == [("http://h:11434/v1/models", "GET", None, 5.0)]
    assert report.latency_ms is not None


def test_untagged_model_matches_latest_only() -> None:
    assert check_provider("http://h/v1", "llama3", fetch=_fetch_returning(_models("llama3:latest"))).ok
    assert not check_provider("http://h/v1", "llama3", fetch=_fetch_returning(_models("llama3:8b"))).ok


def test_missing_model_suggests_pull_and_lists_available() -> None:
    report = check_provider("http://h/v1", "qwen3:8b", fetch=_fetch_returning(_models("a:1", "b:2")))
    assert not report.ok and report.first_failure.name == "model"
    assert "ollama pull qwen3:8b" in report.first_failure.detail
    assert report.available_models == ["a:1", "b:2"]


def test_unreachable_endpoint_and_timeout_and_http_error() -> None:
    def refused(request, timeout):
        raise urllib.error.URLError(ConnectionRefusedError("refused"))

    def timed_out(request, timeout):
        raise TimeoutError("slow")

    def forbidden(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "no", {}, None)

    down = check_provider("http://h/v1", "m", fetch=refused)
    assert not down.ok and "ollama serve" in down.first_failure.detail and len(down.checks) == 1
    assert not check_provider("http://h/v1", "m", fetch=timed_out).ok
    assert "HTTP 403" in check_provider("http://h/v1", "m", fetch=forbidden).first_failure.detail


def test_garbage_and_oversized_responses_fail_closed() -> None:
    for body in (b"not json", b'{"data": [{"name": "x"}]}', b'{"data": "x"}', b"[]"):
        report = check_provider("http://h/v1", "m", fetch=_fetch_returning(body))
        assert not report.ok and report.first_failure.name == "model-list"
    huge = check_provider("http://h/v1", "m", fetch=_fetch_returning(b"x" * 1_000_002))
    assert "large" in huge.first_failure.detail


def test_non_http_schemes_are_rejected_before_any_fetch() -> None:
    def forbidden_fetch(request, timeout):
        raise AssertionError("must not fetch")

    for url in ("file:///etc/passwd", "ftp://h/v1", "localhost:11434/v1", ""):
        report = check_provider(url, "m", fetch=forbidden_fetch)
        assert not report.ok and "http(s)" in report.first_failure.detail


def test_doctor_command_exit_codes(monkeypatch) -> None:
    from clubs.swarm.health import HealthCheck, HealthReport

    ok = HealthReport("http://h/v1", "m", [HealthCheck("endpoint", True, "reachable")])
    bad = HealthReport(
        "http://h/v1", "m", [HealthCheck("model", False, "m is not installed")], available_models=["x:1"],
    )
    monkeypatch.setattr("clubs.cli.check_provider", lambda *a, **k: ok)
    result = runner.invoke(app, ["swarm", "doctor", "--model", "m"])
    assert result.exit_code == 0 and "Ready" in result.output
    monkeypatch.setattr("clubs.cli.check_provider", lambda *a, **k: bad)
    result = runner.invoke(app, ["swarm", "doctor", "--model", "m"])
    assert result.exit_code == 1 and "not installed" in result.output and "x:1" in result.output


def test_run_and_resume_fail_fast_without_creating_a_run(tmp_path, monkeypatch) -> None:
    from clubs.swarm.health import HealthCheck, HealthReport

    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    monkeypatch.setattr(
        "clubs.cli.check_provider",
        lambda *a, **k: HealthReport("http://h/v1", "m", [HealthCheck("endpoint", False, "cannot reach")]),
    )
    monkeypatch.setattr("clubs.cli.OllamaBackend", lambda **kw: (_ for _ in ()).throw(AssertionError("no backend")))
    result = runner.invoke(app, ["swarm", "run", "Analyze architecture", "--path", str(tmp_path)])
    assert result.exit_code == 1 and "preflight failed" in result.output and "cannot reach" in result.output
    assert not (tmp_path / ".clubs/swarm/runs").exists() or not list((tmp_path / ".clubs/swarm/runs").iterdir())


def test_skip_preflight_bypasses_check_and_resume_is_checked(tmp_path, monkeypatch) -> None:
    import pytest as _pytest

    from clubs.swarm import SwarmEngine, SwarmError, SwarmPolicy
    from clubs.swarm.health import HealthCheck, HealthReport
    from clubs.swarm.inference import InferenceRouter, ResourceManager
    from test_swarm_cli import FakeOllamaBackend
    from test_swarm_engine import ACCEPTED, PLAN

    initialize_club(InitAnswers(club_name="Swarm Test", repository_root=tmp_path, main_branch="main"))
    failing = SwarmEngine(
        tmp_path,
        InferenceRouter(
            backend=FakeOllamaBackend(model="m", responses=[PLAN, "Initial", ACCEPTED, RuntimeError("offline")]),
            resources=ResourceManager(max_concurrent_inferences=1),
        ),
        policy=SwarmPolicy(max_plan_retries=0, inference_timeout_seconds=10),
    )
    with _pytest.raises(SwarmError):
        failing.run("Analyze architecture")
    run_id = next((tmp_path / ".clubs/swarm/runs").iterdir()).name
    down = HealthReport("http://h/v1", "m", [HealthCheck("endpoint", False, "cannot reach")])
    monkeypatch.setattr("clubs.cli.check_provider", lambda *a, **k: down)
    resumed = FakeOllamaBackend(model="m", responses=["Refined", ACCEPTED, "Recovered"])
    monkeypatch.setattr("clubs.cli.OllamaBackend", lambda **kw: resumed)

    blocked = runner.invoke(app, ["swarm", "resume", run_id, "--path", str(tmp_path)])
    assert blocked.exit_code == 1 and "preflight failed" in blocked.output and len(resumed.responses) == 3

    allowed = runner.invoke(app, ["swarm", "resume", run_id, "--path", str(tmp_path), "--skip-preflight"])
    assert allowed.exit_code == 0, allowed.output
    assert "Recovered" in allowed.output


def test_http_protocol_errors_and_credentials_are_handled() -> None:
    import http.client

    def garbage(request, timeout):
        raise http.client.BadStatusLine("garbage")

    report = check_provider("http://user:secret@h:11434/v1", "m", fetch=garbage)
    assert not report.ok and report.first_failure.name == "endpoint"
    assert "secret" not in report.base_url and "secret" not in report.first_failure.detail
    ok = check_provider("http://user:secret@h/v1", "m", fetch=_fetch_returning(_models("m")))
    assert ok.ok and "secret" not in ok.base_url
