"""Allowed/forbidden path checking for changed files in a task's worktree.

Never raises: it only reports violations. What the caller does with them is not
this module's business -- but as of `workflow.submit_for_review`, a non-empty
result blocks the active -> review transition (an agent may not silently expand
its own scope), rather than being logged and waved through.
"""

from __future__ import annotations

import fnmatch


def check(changed_paths: list[str], allowed: list[str], forbidden: list[str]) -> list[str]:
    """Return human-readable violation messages for changed_paths; empty if clean."""
    violations = []
    for path in changed_paths:
        if any(fnmatch.fnmatch(path, pattern) for pattern in forbidden):
            violations.append(f"{path} matches a forbidden path pattern")
        elif allowed and not any(fnmatch.fnmatch(path, pattern) for pattern in allowed):
            violations.append(f"{path} is not covered by any allowed path pattern")
    return violations
