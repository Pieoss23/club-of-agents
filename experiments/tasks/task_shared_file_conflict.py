"""Task 3: two agents both required to add their route into the *same* route table
in server.mjs, on purpose -- the objectives are worded so that neither agent can
complete its work without touching the exact same lines the other agent needs.
Designed to surface conflicts/lost updates if a condition has no isolation or
reconciliation for concurrent edits to shared state."""

from __future__ import annotations

from pathlib import Path

from experiments.oracle import http_json, running_server
from experiments.tasks.base import Task

_SHARED_INSTRUCTION = (
    "server.mjs currently 404s on everything. Add a single route table (a plain "
    "object or Map from path to handler) inside server.mjs that both this route and "
    "any other route added to server.mjs will be registered in -- do not create a "
    "second, separate table. Every path not in the table must keep returning HTTP "
    "404 with {\"error\": \"not_found\"}. The server must keep honoring the PORT "
    "environment variable."
)

OBJECTIVE_PING = f"{_SHARED_INSTRUCTION} Register GET /ping in that table, returning HTTP 200 with JSON {{\"pong\": true}}."
OBJECTIVE_STATUS = f"{_SHARED_INSTRUCTION} Register GET /status in that table, returning HTTP 200 with JSON {{\"up\": true}}."


def check(repo_dir: Path) -> tuple[bool, str]:
    with running_server(repo_dir) as port:
        status, body = http_json(port, "/ping")
        if status != 200 or not isinstance(body, dict) or body.get("pong") is not True:
            return False, f"GET /ping returned {status} {body!r}, expected 200 {{pong: true}}"

        status, body = http_json(port, "/status")
        if status != 200 or not isinstance(body, dict) or body.get("up") is not True:
            return False, f"GET /status returned {status} {body!r}, expected 200 {{up: true}}"

    return True, "GET /ping and GET /status both correct despite sharing one route table"


TASK = Task(id="task_shared_file_conflict", objectives=(OBJECTIVE_PING, OBJECTIVE_STATUS), check=check)
