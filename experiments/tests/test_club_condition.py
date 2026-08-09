"""club_condition.py driven end-to-end with DummyProvider (zero-cost, no real
subprocess). DummyProvider writes no real code -- it only appends to NOTES.md and
mechanically self-approves review (see clubs.adapters.dummy) -- so every run here
is expected to mechanically reach tasks/done/ while the oracle still reports
success=False, since server.mjs is never actually touched. That's the point: it
proves the oracle isn't a rubber stamp, not a bug to chase."""

from __future__ import annotations

from pathlib import Path

import pytest

from experiments.club_condition import run_club_condition
from experiments.tasks.task_health_endpoint import TASK as HEALTH_ENDPOINT
from experiments.tasks.task_two_endpoints import TASK as TWO_ENDPOINTS

STARTER_REPO = Path(__file__).resolve().parents[1] / "starter_repo"


def test_dummy_provider_reaches_done_but_oracle_fails(tmp_path: Path) -> None:
    result = run_club_condition(
        HEALTH_ENDPOINT, tmp_path / "workdir", STARTER_REPO,
        provider_type="dummy", max_rounds=10,
    )
    assert result.success is False
    assert result.rounds_used <= 10
    assert "GET /health" in result.evidence or "404" in result.evidence


def test_dummy_provider_multi_worker_task_reaches_done_but_oracle_fails(tmp_path: Path) -> None:
    """Both dummy workers write to the same NOTES.md regardless of task (see
    clubs.adapters.dummy.implement), so this deliberately exercises the
    duplication/merge-conflict path rather than a clean multi-worker merge."""
    result = run_club_condition(
        TWO_ENDPOINTS, tmp_path / "workdir", STARTER_REPO,
        provider_type="dummy", max_rounds=10,
    )
    assert result.success is False
    assert result.duplication_count >= 1
    assert "merge conflict" in result.evidence


def test_round_budget_exhaustion_is_reported_when_too_tight(tmp_path: Path) -> None:
    result = run_club_condition(
        HEALTH_ENDPOINT, tmp_path / "workdir", STARTER_REPO,
        provider_type="dummy", max_rounds=1,
    )
    assert result.success is False
    assert result.rounds_used == 1


def test_unsupported_provider_type_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        run_club_condition(
            HEALTH_ENDPOINT, tmp_path / "workdir", STARTER_REPO,
            provider_type="not-a-real-provider", max_rounds=1,
        )
