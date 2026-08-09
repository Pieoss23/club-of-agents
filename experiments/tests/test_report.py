"""report.py aggregation against small in-memory row lists -- no file I/O needed
for summarize() itself; load_rows()/print_report() get one thin test each."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.report import load_rows, print_report, summarize

ROWS = [
    {"task_id": "task_health_endpoint", "condition": "club", "trial": 1, "success": True,
     "conflict_count": 0, "duplication_count": 0, "rounds_used": 3, "wall_clock_seconds": 1.5},
    {"task_id": "task_health_endpoint", "condition": "club", "trial": 2, "success": False,
     "conflict_count": 1, "duplication_count": 0, "rounds_used": 5, "wall_clock_seconds": 2.5},
    {"task_id": "task_health_endpoint", "condition": "baseline", "trial": 1, "success": False,
     "conflict_count": 2, "duplication_count": 1, "rounds_used": 6, "wall_clock_seconds": 4.0},
]


def test_summarize_groups_by_task_and_condition() -> None:
    summary = summarize(ROWS)
    by_key = {(row["task_id"], row["condition"]): row for row in summary}

    assert set(by_key) == {
        ("task_health_endpoint", "club"),
        ("task_health_endpoint", "baseline"),
    }

    club_row = by_key[("task_health_endpoint", "club")]
    assert club_row["trials"] == 2
    assert club_row["success_rate"] == 0.5
    assert club_row["avg_conflicts"] == 0.5
    assert club_row["avg_duplication"] == 0.0
    assert club_row["avg_rounds"] == 4.0
    assert club_row["avg_seconds"] == 2.0

    baseline_row = by_key[("task_health_endpoint", "baseline")]
    assert baseline_row["trials"] == 1
    assert baseline_row["success_rate"] == 0.0
    assert baseline_row["avg_conflicts"] == 2.0
    assert baseline_row["avg_duplication"] == 1.0


def test_summarize_sorts_by_task_then_condition() -> None:
    summary = summarize(ROWS)
    keys = [(row["task_id"], row["condition"]) for row in summary]
    assert keys == sorted(keys)


def test_load_rows_reads_jsonl_files(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in ROWS) + "\n", encoding="utf-8")

    loaded = load_rows([path])

    assert loaded == ROWS


def test_load_rows_skips_blank_lines(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    path.write_text(json.dumps(ROWS[0]) + "\n\n" + json.dumps(ROWS[1]) + "\n", encoding="utf-8")

    loaded = load_rows([path])

    assert loaded == ROWS[:2]


def test_print_report_does_not_raise() -> None:
    import io

    from rich.console import Console

    console = Console(file=io.StringIO(), width=200)
    print_report(summarize(ROWS), console=console)
    assert "task_health_endpoint" in console.file.getvalue()
