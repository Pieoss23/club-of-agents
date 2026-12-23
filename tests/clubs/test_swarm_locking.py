from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from clubs.swarm import SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.locking import LOCK_NAME, RunLock, RunLockedError
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend
from clubs.swarm import SwarmError


def _engine(tmp_path: Path, responses, **policy) -> tuple[SwarmEngine, FakeBackend]:
    backend = FakeBackend(responses)
    engine = SwarmEngine(
        tmp_path,
        InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0, **policy),
    )
    return engine, backend


def _failed_run(tmp_path: Path, **policy) -> Path:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("offline")], **policy)
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    return next((tmp_path / ".clubs/swarm/runs").iterdir())


def test_lock_is_exclusive_and_released(tmp_path: Path) -> None:
    first = RunLock(tmp_path).acquire()
    with pytest.raises(RunLockedError, match="locked by pid"):
        RunLock(tmp_path).acquire()
    first.release()
    assert not (tmp_path / LOCK_NAME).exists()
    RunLock(tmp_path).acquire().release()


def test_stale_lock_from_dead_process_is_recovered(tmp_path: Path) -> None:
    (tmp_path / LOCK_NAME).write_text(
        json.dumps({"pid": 2**22 + 12345, "host": socket.gethostname(), "acquired_at": "x"}), encoding="utf-8",
    )
    lock = RunLock(tmp_path).acquire()
    assert json.loads((tmp_path / LOCK_NAME).read_text(encoding="utf-8"))["pid"] != 2**22 + 12345
    lock.release()


def test_lock_from_other_host_or_garbage_is_never_stolen(tmp_path: Path) -> None:
    (tmp_path / LOCK_NAME).write_text(json.dumps({"pid": 1, "host": "elsewhere"}), encoding="utf-8")
    with pytest.raises(RunLockedError):
        RunLock(tmp_path).acquire()
    (tmp_path / LOCK_NAME).write_text("garbage", encoding="utf-8")
    with pytest.raises(RunLockedError, match="unreadable"):
        RunLock(tmp_path).acquire()


def test_runs_release_lock_on_success_and_failure(tmp_path: Path) -> None:
    run_dir = _failed_run(tmp_path)
    assert not (run_dir / LOCK_NAME).exists()
    engine, _ = _engine(tmp_path, ["Refined", ACCEPTED, "Final"])
    engine.resume(run_dir.name)
    assert not (run_dir / LOCK_NAME).exists()


def test_resume_refuses_run_held_by_live_process_without_mutation(tmp_path: Path) -> None:
    run_dir = _failed_run(tmp_path)
    held = RunLock(run_dir).acquire()
    before = (run_dir / "events.jsonl").read_bytes()
    engine, backend = _engine(tmp_path, [])
    with pytest.raises(SwarmError, match="locked"):
        engine.resume(run_dir.name)
    assert (run_dir / "events.jsonl").read_bytes() == before
    assert backend.prompts == []
    assert (run_dir / LOCK_NAME).exists()  # the other holder's lock is untouched
    held.release()


def test_inference_latency_is_recorded(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"])
    result = engine.run("Analyze architecture")
    run_dir = Path(result.run_directory)
    record = json.loads(next((run_dir / "inference").glob("001-*.json")).read_text(encoding="utf-8"))
    assert record["duration_seconds"] >= 0 and record["response_chars"] == len(PLAN)
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all("duration_seconds" in e for e in events if e["type"] == "inference.completed")


def test_inference_budget_stops_run_and_is_resumable_with_larger_budget_rejected_by_policy(tmp_path: Path) -> None:
    engine, backend = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, "never"], max_inferences=3)
    with pytest.raises(SwarmError, match="inference budget exhausted"):
        engine.run("Analyze architecture")
    assert len(backend.prompts) == 3
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    assert not (run_dir / LOCK_NAME).exists()
    bigger, _ = _engine(tmp_path, [], max_inferences=10)
    with pytest.raises(SwarmError, match="policy does not match"):
        bigger.resume(run_dir.name)


def test_run_time_budget_stops_run(tmp_path: Path, monkeypatch) -> None:
    now = [0.0]
    monkeypatch.setattr("clubs.swarm.engine.time.monotonic", lambda: now[0])
    engine, backend = _engine(tmp_path, [PLAN, "never"], max_run_seconds=5)
    original = backend.complete

    def slow_complete(prompt: str, *, timeout_seconds: int) -> str:
        now[0] += 100.0  # each inference "takes" 100 s
        return original(prompt, timeout_seconds=timeout_seconds)

    backend.complete = slow_complete  # type: ignore[method-assign]
    with pytest.raises(SwarmError, match="run time budget exhausted"):
        engine.run("Analyze architecture")
    assert len(backend.prompts) == 1


# ---- TASK-034 hardening -------------------------------------------------------------------------------------
import os
import threading

from clubs.swarm.locking import TAKEOVER_NAME


def _stale_lock(path: Path) -> str:
    raw = json.dumps({"pid": 2**22 + 4242, "host": socket.gethostname(), "acquired_at": "x", "token": "dead"})
    (path / LOCK_NAME).write_text(raw, encoding="utf-8")
    return raw


def test_loser_of_takeover_race_never_deletes_the_winners_fresh_lock(tmp_path: Path) -> None:
    observed = _stale_lock(tmp_path)
    winner, loser = RunLock(tmp_path), RunLock(tmp_path)
    winner.acquire()  # completes its takeover between the loser's read and the loser's takeover
    with pytest.raises(RunLockedError, match="changed during recovery"):
        loser._take_over(observed, "pid x")
    assert winner._held and not loser._held
    assert json.loads((tmp_path / LOCK_NAME).read_text(encoding="utf-8"))["token"] == winner._token
    winner.release()
    assert not (tmp_path / LOCK_NAME).exists()


def test_exactly_one_thread_wins_a_stale_lock_race(tmp_path: Path) -> None:
    _stale_lock(tmp_path)
    locks = [RunLock(tmp_path) for _ in range(12)]
    barrier = threading.Barrier(len(locks))
    outcomes: list[bool] = []

    def worker(lock: RunLock) -> None:
        barrier.wait()
        try:
            lock.acquire()
            outcomes.append(True)
        except RunLockedError:
            outcomes.append(False)

    threads = [threading.Thread(target=worker, args=(lock,)) for lock in locks]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert outcomes.count(True) == 1 and sum(lock._held for lock in locks) == 1
    assert not (tmp_path / TAKEOVER_NAME).exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_release_only_removes_its_own_lock(tmp_path: Path) -> None:
    mine = RunLock(tmp_path).acquire()
    (tmp_path / LOCK_NAME).write_text(json.dumps({"pid": 1, "host": "x", "token": "someone-else"}), encoding="utf-8")
    mine.release()
    assert (tmp_path / LOCK_NAME).exists()


def test_unreadable_lock_blocks_until_old_then_is_recovered(tmp_path: Path) -> None:
    (tmp_path / LOCK_NAME).write_text("", encoding="utf-8")
    with pytest.raises(RunLockedError, match="delete it manually"):
        RunLock(tmp_path).acquire()
    old = (tmp_path / LOCK_NAME).stat().st_mtime - 3600
    os.utime(tmp_path / LOCK_NAME, (old, old))
    lock = RunLock(tmp_path).acquire()
    assert lock._held
    lock.release()


def test_takeover_mutex_blocks_fresh_and_is_reclaimed_when_stale(tmp_path: Path) -> None:
    _stale_lock(tmp_path)
    (tmp_path / TAKEOVER_NAME).write_text("", encoding="utf-8")
    with pytest.raises(RunLockedError, match="recovering"):
        RunLock(tmp_path).acquire()
    old = (tmp_path / TAKEOVER_NAME).stat().st_mtime - 3600
    os.utime(tmp_path / TAKEOVER_NAME, (old, old))
    RunLock(tmp_path).acquire().release()


def test_published_lock_is_always_complete(tmp_path: Path) -> None:
    lock = RunLock(tmp_path).acquire()
    payload = json.loads((tmp_path / LOCK_NAME).read_text(encoding="utf-8"))
    assert payload["pid"] == os.getpid() and payload["token"] == lock._token
    assert not list(tmp_path.glob("*.tmp"))
    lock.release()


# ---- TASK-035: filesystems without hard links ---------------------------------------------------------------
def _no_hard_links(monkeypatch) -> None:
    def refuse(src, dst, **kwargs):
        raise OSError(95, "hard links not supported")

    monkeypatch.setattr("clubs.swarm.locking.os.link", refuse)


def test_lock_falls_back_to_exclusive_create_without_hard_links(tmp_path: Path, monkeypatch) -> None:
    _no_hard_links(monkeypatch)
    first = RunLock(tmp_path).acquire()
    payload = json.loads((tmp_path / LOCK_NAME).read_text(encoding="utf-8"))
    assert payload["token"] == first._token and not list(tmp_path.glob("*.tmp"))
    with pytest.raises(RunLockedError, match="locked by pid"):
        RunLock(tmp_path).acquire()
    first.release()
    assert not (tmp_path / LOCK_NAME).exists()


def test_stale_takeover_works_without_hard_links(tmp_path: Path, monkeypatch) -> None:
    _no_hard_links(monkeypatch)
    _stale_lock(tmp_path)
    lock = RunLock(tmp_path).acquire()
    assert lock._held
    lock.release()


def test_uncreatable_lock_is_a_run_locked_error_not_a_raw_oserror(tmp_path: Path) -> None:
    with pytest.raises(RunLockedError, match="cannot create run lock"):
        RunLock(tmp_path / "does-not-exist").acquire()


def test_resume_reports_uncreatable_lock_as_swarm_error(tmp_path: Path, monkeypatch) -> None:
    engine, _ = _engine(tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("offline")])
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())

    def broken(self) -> None:
        raise RunLockedError("cannot create run lock: disk full")

    monkeypatch.setattr(RunLock, "_create", broken)
    resumed, backend = _engine(tmp_path, [])
    with pytest.raises(SwarmError, match="cannot resume .*disk full"):
        resumed.resume(run_dir.name)
    assert backend.prompts == []
