"""Task 1: one route, one file. Low coordination need -- mostly checks whether a
condition can produce working code at all."""

from __future__ import annotations

from pathlib import Path

from experiments.oracle import http_json, running_server
from experiments.tasks.base import Task

OBJECTIVE = (
    "Add a GET /health route to server.mjs (currently 404s on everything). "
    "It must return HTTP 200 with a JSON body {\"status\": \"ok\"}. "
    "Every other path must keep returning HTTP 404 with {\"error\": \"not_found\"}, "
    "exactly as it does today. The server must keep honoring the PORT environment "
    "variable to choose which port to listen on."
)


def check(repo_dir: Path) -> tuple[bool, str]:
    with running_server(repo_dir) as port:
        status, body = http_json(port, "/health")
        if status != 200:
            return False, f"GET /health returned {status}, expected 200"
        if not isinstance(body, dict) or body.get("status") != "ok":
            return False, f"GET /health body was {body!r}, expected status:'ok'"

        status, body = http_json(port, "/does-not-exist")
        if status != 404:
            return False, f"GET /does-not-exist returned {status}, expected 404 (regression in existing behavior)"

    return True, "GET /health -> 200 {status:ok}; unknown routes still 404"


TASK = Task(id="task_health_endpoint", objectives=(OBJECTIVE,), check=check)
