"""Single-writer run lock with same-host stale-lock recovery.

Design:
* The lock file is published atomically and complete: the payload is written to a unique temporary file
  and hard-linked to ``.lock`` (``os.link`` fails if the target exists), so a reader never sees a partial lock.
* Stale recovery (dead pid on this host, or an unreadable lock older than ``UNREADABLE_GRACE_SECONDS``) is
  serialized by a short-lived ``.lock.takeover`` mutex. Under the mutex the lock is re-read and its identity
  re-verified, so a process that lost the race never deletes a lock that another process just acquired.
* ``release`` only removes a lock that still carries this holder's token.
The lock is advisory and protects cooperating CoA processes on one filesystem, not against a hostile actor.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import time
import uuid
from contextlib import suppress
from pathlib import Path

from clubs.swarm.models import now_iso

LOCK_NAME = ".lock"
TAKEOVER_NAME = ".lock.takeover"
UNREADABLE_GRACE_SECONDS = 60.0
TAKEOVER_STALE_SECONDS = 60.0


class RunLockedError(RuntimeError):
    """Another live process holds the run, or the lock cannot be safely recovered."""


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            # Access denied means the process exists but belongs to someone else: treat as alive.
            return ctypes.GetLastError() == 5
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
        self._takeover = run_path / TAKEOVER_NAME
        self._token = uuid.uuid4().hex
        self._held = False

    # -- creation -----------------------------------------------------------------------------------
    def _payload(self) -> str:
        return json.dumps({
            "pid": os.getpid(), "host": socket.gethostname(), "acquired_at": now_iso(), "token": self._token,
        })

    def _create(self) -> None:
        """Publish a complete lock file.

        Raises FileExistsError if a lock exists and RunLockedError if a lock cannot be created at all. Uses
        temp file + hard link (atomic and complete); on filesystems without hard links (FAT/exFAT, some SMB
        shares, some bind mounts) it falls back to O_EXCL creation followed by write + fsync.
        """
        temp = self.path.with_name(f"{LOCK_NAME}.{uuid.uuid4().hex}.tmp")
        try:
            temp.write_text(self._payload(), encoding="utf-8")
        except OSError as error:
            raise RunLockedError(f"cannot create run lock in {self.path.parent}: {error}") from None
        try:
            try:
                os.link(temp, self.path)
            except FileExistsError:
                raise
            except OSError:
                self._create_exclusive()
        finally:
            with suppress(OSError):
                temp.unlink()
        self._held = True

    def _create_exclusive(self) -> None:
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)  # FileExistsError propagates
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(self._payload())
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as error:
            with suppress(OSError):
                self.path.unlink()
            raise RunLockedError(f"cannot write run lock {self.path}: {error}") from None

    # -- inspection -----------------------------------------------------------------------------------
    def _read_raw(self) -> str | None:
        try:
            return self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError):
            return ""

    @staticmethod
    def _parse(raw: str) -> tuple[int, str] | None:
        try:
            holder = json.loads(raw)
            return int(holder["pid"]), str(holder["host"])
        except (ValueError, KeyError, TypeError):
            return None

    def _is_stale(self, raw: str) -> tuple[bool, str]:
        """(stale?, human description of the holder)."""
        parsed = self._parse(raw)
        if parsed is None:
            try:
                age = time.time() - self.path.stat().st_mtime
            except OSError:
                return False, "an unreadable lock"
            hint = f"unreadable lock file {self.path}; delete it manually if no run is active"
            return age > UNREADABLE_GRACE_SECONDS, hint
        pid, host = parsed
        description = f"pid {pid} on {host}"
        if host != socket.gethostname():
            return False, description
        return not pid_alive(pid), description

    # -- acquisition ----------------------------------------------------------------------------------
    def acquire(self) -> "RunLock":
        try:
            self._create()
            return self
        except FileExistsError:
            pass
        raw = self._read_raw()
        if raw is None:  # released between our attempts
            return self._retry_create()
        stale, description = self._is_stale(raw)
        if not stale:
            raise RunLockedError(f"run is locked by {description}")
        return self._take_over(raw, description)

    def _retry_create(self) -> "RunLock":
        try:
            self._create()
        except FileExistsError:
            raise RunLockedError("run lock was taken by another process") from None
        return self

    def _enter_takeover(self) -> None:
        for _ in range(2):
            try:
                os.close(os.open(self._takeover, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return
            except FileExistsError:
                try:
                    age = time.time() - self._takeover.stat().st_mtime
                except OSError:
                    continue
                if age > TAKEOVER_STALE_SECONDS:
                    with suppress(OSError):
                        self._takeover.unlink()
                    continue
                break
        raise RunLockedError("another process is recovering this run lock; retry shortly")

    def _take_over(self, observed_raw: str, description: str) -> "RunLock":
        self._enter_takeover()
        try:
            current = self._read_raw()
            if current is not None and current != observed_raw:
                raise RunLockedError("run lock changed during recovery; it is held by another process")
            if current is not None:
                try:
                    self.path.unlink()
                except FileNotFoundError:
                    pass
                except OSError as error:
                    raise RunLockedError(f"cannot remove stale lock of {description}: {error}") from None
            return self._retry_create()
        finally:
            with suppress(OSError):
                self._takeover.unlink()

    def release(self) -> None:
        if not self._held:
            return
        self._held = False
        raw = self._read_raw()
        if raw is None:
            return
        try:
            if json.loads(raw).get("token") != self._token:
                return  # someone else's lock now; never delete it
        except (ValueError, AttributeError):
            return
        with suppress(OSError):
            self.path.unlink()

    def __enter__(self) -> "RunLock":
        return self.acquire()

    def __exit__(self, *exc: object) -> None:
        self.release()
