"""End-to-end run_harness.py with --provider dummy (zero-cost): the whole
task x condition x trial loop, JSONL row shape, and the real-provider
confirmation gate -- all exercised without ever spawning a real claude/codex
subprocess. --output is always pinned to tmp_path so these tests never touch
the real experiments/results/ directory."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.run_harness import parse_args, run

TASK_ID = "task_health_endpoint"


def test_dummy_provider_produces_valid_jsonl_rows(tmp_path: Path) -> None:
    output = tmp_path / "results.jsonl"
    args = parse_args([
        "--provider", "dummy", "--trials", "1",
        "--tasks", TASK_ID,
        "--conditions", "club", "baseline",
        "--output", str(output), "--yes",
    ])

    returned = run(args)

    assert returned == output
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 2
    assert {row["condition"] for row in rows} == {"club", "baseline"}

    required_keys = {
        "success", "evidence", "rounds_used", "conflict_count", "duplication_count",
        "work_dir", "task_id", "condition", "trial", "provider", "wall_clock_seconds",
    }
    for row in rows:
        assert required_keys <= row.keys()
        assert row["task_id"] == TASK_ID
        assert row["provider"] == "dummy"
        assert row["trial"] == 1
        assert isinstance(row["success"], bool)
        assert isinstance(row["wall_clock_seconds"], (int, float))


def test_multiple_trials_are_all_recorded(tmp_path: Path) -> None:
    output = tmp_path / "results.jsonl"
    args = parse_args([
        "--provider", "dummy", "--trials", "2",
        "--tasks", TASK_ID, "--conditions", "baseline",
        "--output", str(output), "--yes",
    ])

    run(args)

    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert sorted(row["trial"] for row in rows) == [1, 2]


def test_unknown_task_id_raises(tmp_path: Path) -> None:
    args = parse_args([
        "--provider", "dummy", "--tasks", "not-a-real-task",
        "--output", str(tmp_path / "results.jsonl"), "--yes",
    ])
    with pytest.raises(SystemExit):
        run(args)


def test_real_provider_without_yes_requires_confirmation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Declining the prompt must abort before any real subprocess is ever spawned."""
    monkeypatch.setattr("builtins.input", lambda *_: "no")
    args = parse_args([
        "--provider", "claude", "--tasks", TASK_ID,
        "--output", str(tmp_path / "results.jsonl"),
    ])
    with pytest.raises(SystemExit):
        run(args)
    assert not (tmp_path / "results.jsonl").exists()
