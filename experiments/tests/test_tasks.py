"""Proves each task's oracle is discriminative, not a rubber stamp: it must fail
against the raw unmodified starter and pass against a hand-written
reference-correct server.mjs. If either direction fails, the oracle itself is
broken (too strict or too lenient), independent of any condition under test."""

from __future__ import annotations

from pathlib import Path

from experiments.tasks import ALL_TASKS
from experiments.tasks.task_health_endpoint import TASK as HEALTH_ENDPOINT
from experiments.tasks.task_shared_file_conflict import TASK as SHARED_FILE_CONFLICT
from experiments.tasks.task_two_endpoints import TASK as TWO_ENDPOINTS

_ENTRY_GUARD = """
function isDirectCliEntry(metaUrl = import.meta.url, argv = process.argv) {
  return Boolean(argv[1]) && metaUrl === pathToFileURL(resolve(argv[1])).href;
}

if (isDirectCliEntry()) {
  const requestedPort = Number(process.env.PORT) || 3000;
  const server = createApp().listen(requestedPort, '127.0.0.1', () => {
    console.log(`listening on ${server.address().port}`);
  });
}
"""

_HEADER = """import { createServer } from 'node:http';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
"""

HEALTH_ENDPOINT_REFERENCE = (
    _HEADER
    + """
export function createApp() {
  return createServer((request, response) => {
    if (request.url === '/health') {
      response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });
      response.end(JSON.stringify({ status: 'ok' }));
      return;
    }
    response.writeHead(404, { 'content-type': 'application/json; charset=utf-8' });
    response.end(JSON.stringify({ error: 'not_found' }));
  });
}
"""
    + _ENTRY_GUARD
)

TWO_ENDPOINTS_REFERENCE = (
    _HEADER
    + """
export function createApp() {
  return createServer((request, response) => {
    if (request.url === '/version') {
      response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });
      response.end(JSON.stringify({ version: '1.0.0' }));
      return;
    }
    if (request.url === '/time') {
      response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });
      response.end(JSON.stringify({ now: new Date().toISOString() }));
      return;
    }
    response.writeHead(404, { 'content-type': 'application/json; charset=utf-8' });
    response.end(JSON.stringify({ error: 'not_found' }));
  });
}
"""
    + _ENTRY_GUARD
)

SHARED_FILE_CONFLICT_REFERENCE = (
    _HEADER
    + """
const routes = {
  '/ping': (request, response) => {
    response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });
    response.end(JSON.stringify({ pong: true }));
  },
  '/status': (request, response) => {
    response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });
    response.end(JSON.stringify({ up: true }));
  },
};

export function createApp() {
  return createServer((request, response) => {
    const handler = routes[request.url];
    if (handler) {
      handler(request, response);
      return;
    }
    response.writeHead(404, { 'content-type': 'application/json; charset=utf-8' });
    response.end(JSON.stringify({ error: 'not_found' }));
  });
}
"""
    + _ENTRY_GUARD
)

REFERENCES = {
    HEALTH_ENDPOINT.id: HEALTH_ENDPOINT_REFERENCE,
    TWO_ENDPOINTS.id: TWO_ENDPOINTS_REFERENCE,
    SHARED_FILE_CONFLICT.id: SHARED_FILE_CONFLICT_REFERENCE,
}


def test_every_task_has_a_reference_fixture() -> None:
    assert set(REFERENCES) == {task.id for task in ALL_TASKS}


def test_all_tasks_fail_against_unmodified_starter(starter_copy: Path) -> None:
    for task in ALL_TASKS:
        passed, evidence = task.check(starter_copy)
        assert not passed, f"{task.id} unexpectedly passed against the raw unmodified starter: {evidence}"


def test_all_tasks_pass_against_their_reference_server(starter_copy: Path) -> None:
    for task in ALL_TASKS:
        (starter_copy / "server.mjs").write_text(REFERENCES[task.id], encoding="utf-8")
        passed, evidence = task.check(starter_copy)
        assert passed, f"{task.id} failed against its own reference-correct server.mjs: {evidence}"
