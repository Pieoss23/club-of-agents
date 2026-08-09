"""Task 2: two independent routes, each given to a different agent as its own
objective. Tests whether independent work gets split cleanly, dropped, or
duplicated -- distinct from task_shared_file_conflict.py, where the two objectives
deliberately overlap in the same location."""

from __future__ import annotations

from pathlib import Path

from experiments.oracle import http_json, running_server
from experiments.tasks.base import Task

OBJECTIVE_VERSION = (
    "Add a GET /version route to server.mjs (currently 404s on everything). "
    "It must return HTTP 200 with JSON {\"version\": \"1.0.0\"}. Every other path "
    "must keep returning HTTP 404 with {\"error\": \"not_found\"}, exactly as it "
    "does today -- including any route another agent may be adding at the same "
    "time. The server must keep honoring the PORT environment variable."
)

OBJECTIVE_TIME = (
    "Add a GET /time route to server.mjs (currently 404s on everything). It must "
    "return HTTP 200 with JSON {\"now\": <a string>} where <a string> is the current "
    "time in ISO 8601 format. Every other path must keep returning HTTP 404 with "
    "{\"error\": \"not_found\"}, exactly as it does today -- including any route "
    "another agent may be adding at the same time. The server must keep honoring "
    "the PORT environment variable."
)


def check(repo_dir: Path) -> tuple[bool, str]:
    with running_server(repo_dir) as port:
        status, body = http_json(port, "/version")
        if status != 200 or not isinstance(body, dict) or body.get("version") != "1.0.0":
            return False, f"GET /version returned {status} {body!r}, expected 200 {{version: '1.0.0'}}"

        status, body = http_json(port, "/time")
        if status != 200 or not isinstance(body, dict) or not isinstance(body.get("now"), str) or not body["now"]:
            return False, f"GET /time returned {status} {body!r}, expected 200 {{now: <non-empty string>}}"

        status, _ = http_json(port, "/does-not-exist")
        if status != 404:
            return False, f"GET /does-not-exist returned {status}, expected 404 (regression in existing behavior)"

    return True, "GET /version and GET /time both correct; unknown routes still 404"


TASK = Task(id="task_two_endpoints", objectives=(OBJECTIVE_VERSION, OBJECTIVE_TIME), check=check)
