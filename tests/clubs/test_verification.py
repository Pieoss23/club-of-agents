from __future__ import annotations

import subprocess
from pathlib import Path

from clubs import verification


def _fake_run(*, returncode: int, stdout: str = "", stderr: str = ""):
    def run(args, **kwargs):
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=stderr)
    return run


def test_run_verification_commands_all_pass(tmp_path: Path) -> None:
    passed, transcript = verification.run_verification_commands(
        tmp_path, ["pytest -q"], run=_fake_run(returncode=0, stdout="3 passed"),
    )
    assert passed is True
    assert "3 passed" in transcript
    assert "exit code: 0" in transcript


def test_run_verification_commands_one_failure_fails_the_whole_batch(tmp_path: Path) -> None:
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        returncode = 0 if args[0] == "pytest" else 1
        return subprocess.CompletedProcess(args, returncode, stdout="", stderr="boom" if returncode else "")
    passed, transcript = verification.run_verification_commands(tmp_path, ["pytest -q", "flake8 ."], run=run)
    assert passed is False
    assert len(calls) == 2
    assert "boom" in transcript


def test_run_verification_commands_missing_binary_counts_as_failure(tmp_path: Path) -> None:
    def run(args, **kwargs):
        raise FileNotFoundError("no such file")
    passed, transcript = verification.run_verification_commands(tmp_path, ["does-not-exist"], run=run)
    assert passed is False
    assert "failed to start" in transcript


def test_run_verification_commands_timeout_counts_as_failure(tmp_path: Path) -> None:
    def run(args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args, timeout=1)
    passed, transcript = verification.run_verification_commands(tmp_path, ["sleep 999"], run=run, timeout=1)
    assert passed is False
    assert "timed out" in transcript


def test_run_verification_commands_empty_list_passes_trivially(tmp_path: Path) -> None:
    passed, transcript = verification.run_verification_commands(tmp_path, [], run=_fake_run(returncode=0))
    assert passed is True
    assert transcript == ""
