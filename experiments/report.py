"""Aggregate one or more experiments/results/*.jsonl files into a summary table.

    python -m experiments.report experiments/results/20260728T120000Z.jsonl
    python -m experiments.report experiments/results/*.jsonl
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from rich.console import Console
from rich.table import Table


def load_rows(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["task_id"], row["condition"])].append(row)

    summary = []
    for (task_id, condition), group in sorted(groups.items()):
        n = len(group)
        summary.append({
            "task_id": task_id,
            "condition": condition,
            "trials": n,
            "success_rate": sum(1 for row in group if row["success"]) / n,
            "avg_conflicts": sum(row["conflict_count"] for row in group) / n,
            "avg_duplication": sum(row["duplication_count"] for row in group) / n,
            "avg_rounds": sum(row["rounds_used"] for row in group) / n,
            "avg_seconds": sum(row["wall_clock_seconds"] for row in group) / n,
        })
    return summary


def print_report(summary: list[dict], console: Console | None = None) -> None:
    console = console or Console()
    table = Table("Task", "Condition", "Trials", "Success", "Avg conflicts", "Avg duplication", "Avg rounds", "Avg seconds")
    for row in summary:
        table.add_row(
            row["task_id"], row["condition"], str(row["trials"]),
            f"{row['success_rate']:.0%}", f"{row['avg_conflicts']:.1f}",
            f"{row['avg_duplication']:.1f}", f"{row['avg_rounds']:.1f}", f"{row['avg_seconds']:.1f}",
        )
    console.print(table)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path, help="one or more results/*.jsonl files")
    args = parser.parse_args(argv)

    missing = [path for path in args.results if not path.is_file()]
    if missing:
        raise SystemExit(f"Not found: {', '.join(str(path) for path in missing)}")

    rows = load_rows(args.results)
    if not rows:
        print("No rows in the given results file(s).")
        return
    print_report(summarize(rows))


if __name__ == "__main__":
    main()
