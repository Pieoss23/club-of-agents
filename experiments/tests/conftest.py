from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

STARTER_REPO = REPO_ROOT / "experiments" / "starter_repo"


@pytest.fixture
def starter_copy(tmp_path: Path) -> Path:
    """A plain (non-git) copy of the harness starter -- for oracle/task tests that
    only need a directory to run `node server.mjs` in, not a real repo."""
    destination = tmp_path / "starter"
    shutil.copytree(STARTER_REPO, destination)
    return destination
