"""Shared result shape both conditions report back to run_harness.py."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass(frozen=True)
class ConditionResult:
    success: bool
    evidence: str
    """Oracle's own explanation, or the reason the condition never got a chance to
    reach the oracle (e.g. "merge conflict", "round budget exhausted")."""
    rounds_used: int
    conflict_count: int
    duplication_count: int
    work_dir: Path
    """Where this run's artifacts live (club root or shared baseline directory) --
    kept for manual inspection, not serialized into the results row."""

    def to_row(self, *, task_id: str, condition: str, trial: int, provider: str, wall_clock_seconds: float) -> dict:
        row = asdict(self)
        row.pop("work_dir")
        row.update(
            task_id=task_id, condition=condition, trial=trial, provider=provider,
            wall_clock_seconds=wall_clock_seconds, work_dir=str(self.work_dir),
        )
        return row
