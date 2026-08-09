"""Shared Task shape for the harness's synthetic task suite."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class Task:
    id: str
    objectives: tuple[str, ...]
    check: Callable[[Path], tuple[bool, str]]
    """One objective per agent that should receive independent work on this task --
    length 1 for a normal single-agent task, length 2+ for a task deliberately
    designed to need multiple agents editing overlapping scope (see
    task_shared_file_conflict.py). check(repo_dir) -> (passed, evidence) must
    actually exercise the resulting server over HTTP (see experiments/oracle.py) --
    never trust either condition's own self-report of success."""
