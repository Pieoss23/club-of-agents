"""Objective, HTTP-based pass/fail checkers for harness tasks.

Deliberately doesn't trust either condition's self-report (mirrors
`clubs.workflow.finalize_review`'s "the provider proposes, this decides" split):
every oracle actually starts the resulting `server.mjs` on a real port and makes
real HTTP requests against it, then shuts it down. No stdout parsing, no assumptions
about how the agent structured the code beyond "node server.mjs, honoring the PORT
env var" -- the exact same contract the project's own dogfood server already uses
(see docs/dogfood-example.md).
"""

from __future__ import annotations

import contextlib
import json
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


class OracleError(RuntimeError):
    """The server under test never became reachable, or crashed on startup."""


def free_port() -> int:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextlib.contextmanager
def running_server(repo_dir: Path, *, entry: str = "server.mjs", startup_timeout: float = 10.0):
    """Start `node <entry>` with PORT set to a free port, wait until it accepts
    connections, yield that port, then always terminate the process on exit."""
    import os

    port = free_port()
    env = os.environ.copy()
    env["PORT"] = str(port)
    proc = subprocess.Popen(
        ["node", entry],
        cwd=repo_dir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        deadline = time.monotonic() + startup_timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                output = proc.stdout.read() if proc.stdout else ""
                raise OracleError(f"node {entry} exited before accepting connections (code {proc.returncode}): {output[:2000]}")
            with contextlib.suppress(OSError):
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            time.sleep(0.1)
        else:
            raise OracleError(f"node {entry} never became reachable on port {port} within {startup_timeout}s")
        yield port
    finally:
        proc.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=5)
        if proc.poll() is None:
            proc.kill()


def http_json(port: int, path: str, *, method: str = "GET", timeout: float = 5.0) -> tuple[int, dict | None]:
    """GET/etc a route and return (status_code, parsed_json_or_None)."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            raw = response.read()
    except urllib.error.HTTPError as error:
        status = error.code
        raw = error.read()
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = None
    return status, parsed
