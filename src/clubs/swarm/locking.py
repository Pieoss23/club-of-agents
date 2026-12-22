"""Single-writer run lock with same-host stale-lock recovery."""

from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

from clubs.swarm.models import now_iso

LOCK_NAME = ".lock"


class RunLockedError(RuntimeError):
    """Another live process holds the run."""


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class RunLock:
    """Exclusive lock file inside a run directory. Use as a context manager."""

    def __init__(self, run_path: Path) -> None:
        self.path = run_path / LOCK_NAME
        self._held = False

    def _payload(self) -> str:
        return json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "acquired_at": now_iso()})

    def _create(self) -> None:
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(self._payload())
        self._held = True

    def acquire(self) -> "RunLock":
        try:
            self._create()
            return self
        except FileExistsError:
            pass
        try:
            holder = json.loads(self.path.read_text(encoding="utf-8"))
            pid, host = int(holder["pid"]), str(holder["host"])
        except (OSError, ValueError, KeyError, TypeError):
            raise RunLockedError(f"run is locked by an unreadable lock file: {self.path}") from None
        if host != socket.gethostname() or pid_alive(pid):
            raise RunLockedError(f"run is locked by pid {pid} on {host}")
        # Stale lock from a dead process on this host: take over.
        try:
            self.path.unlink()
            self._create()
        except FileExistsError:
            raise RunLockedError("run lock was taken by another process during recovery") from None
        return self

    def release(self) -> None:
        if self._held:
            self._held = False
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass

    def __enter__(self) -> "RunLock":
        return self.acquire()

    def __exit__(self, *exc: object) -> None:
        self.release()
