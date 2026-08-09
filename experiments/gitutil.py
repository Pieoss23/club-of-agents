"""Thin git subprocess helpers shared by both conditions -- harness-only, not part
of `clubs.git_ops` since these are experiment-scratch-repo concerns, not `club`
product functionality."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def setup_scratch_repo(workdir: Path, starter_repo: Path) -> None:
    """Copy starter_repo's contents into workdir and make it a fresh git repo on
    branch 'main' with one commit -- the common starting point for every trial."""
    for item in starter_repo.iterdir():
        destination = workdir / item.name
        if item.is_dir():
            shutil.copytree(item, destination)
        else:
            shutil.copy2(item, destination)
    run_git(workdir, "init")
    run_git(workdir, "config", "user.email", "harness@club.local")
    run_git(workdir, "config", "user.name", "Harness")
    run_git(workdir, "add", "-A")
    run_git(workdir, "commit", "-m", "starter")
    run_git(workdir, "branch", "-M", "main")
