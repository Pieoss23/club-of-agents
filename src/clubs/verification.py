"""Independent test execution -- the control plane's own check that a reviewer's
approval is warranted, instead of trusting a provider's self-reported verdict.

Mirrors the injectable-subprocess pattern used by adapters/shell.py: `run` is always
faked in tests, never a real subprocess.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path
from typing import Callable


def run_required_tests(
    worktree: Path,
    required_tests: list[str],
    *,
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    timeout: int = 600,
) -> tuple[bool, str]:
    """Run each command in `worktree`, in order. Returns (all_passed, transcript).

    A command that can't even start (missing binary, timeout) counts as failed --
    the transcript records why instead of raising, since a failed independent check
    is exactly the outcome that should turn an LLM's approval into a rejection."""
    passed = True
    sections = []
    for command in required_tests:
        try:
            result = run(shlex.split(command), cwd=worktree, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            passed = False
            sections.append(f"$ {command}\n(timed out after {timeout}s)")
            continue
        except FileNotFoundError as error:
            passed = False
            sections.append(f"$ {command}\n(failed to start: {error})")
            continue

        if result.returncode != 0:
            passed = False
        sections.append(
            f"$ {command}\nexit code: {result.returncode}\n"
            f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
        )

    return passed, "\n\n".join(sections)
