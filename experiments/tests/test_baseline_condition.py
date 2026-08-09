"""baseline_condition.py driven with two provider styles:

- provider_type="dummy": canned immediate "DONE" reply, zero file edits -- the
  cheap sanity path, expect a single round and a failing oracle (dummy never
  writes real code).
- provider_type="claude" with an injected `run` (same fake-subprocess pattern
  `tests/clubs/test_adapters_claude.py` uses for the real adapter): a scripted
  sequence of replies that also perform real file edits in `cwd`, so the
  conflict/duplication detection logic in run_baseline_condition itself gets
  exercised against real git diffs and a real (possibly broken) server.mjs --
  still zero-cost, no network calls.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from experiments.baseline_condition import run_baseline_condition
from experiments.tasks.task_health_endpoint import TASK as HEALTH_ENDPOINT
from experiments.tasks.task_two_endpoints import TASK as TWO_ENDPOINTS

STARTER_REPO = Path(__file__).resolve().parents[1] / "starter_repo"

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

VALID_TWO_ENDPOINTS_SERVER = (
    "import { createServer } from 'node:http';\n"
    "import { resolve } from 'node:path';\n"
    "import { pathToFileURL } from 'node:url';\n"
    "\n"
    "export function createApp() {\n"
    "  return createServer((request, response) => {\n"
    "    if (request.url === '/version') {\n"
    "      response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });\n"
    "      response.end(JSON.stringify({ version: '1.0.0' }));\n"
    "      return;\n"
    "    }\n"
    "    if (request.url === '/time') {\n"
    "      response.writeHead(200, { 'content-type': 'application/json; charset=utf-8' });\n"
    "      response.end(JSON.stringify({ now: new Date().toISOString() }));\n"
    "      return;\n"
    "    }\n"
    "    response.writeHead(404, { 'content-type': 'application/json; charset=utf-8' });\n"
    "    response.end(JSON.stringify({ error: 'not_found' }));\n"
    "  });\n"
    "}\n" + _ENTRY_GUARD
)

BROKEN_SERVER = "this is not valid javascript {{{\n"


def _claude_stdout(reply: str) -> str:
    return json.dumps({"result": reply})


def _scripted_run(script: list[tuple[dict[str, str] | None, str]]):
    """Consumes (file_edits, reply) tuples in call order; edits are written into
    `cwd` before the canned reply is returned, standing in for a real agent's
    file edits + response in one fake subprocess call."""
    calls = list(script)

    def run(args, *, cwd, **kwargs):
        edits, reply = calls.pop(0)
        if edits:
            for name, content in edits.items():
                (Path(cwd) / name).write_text(content, encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, stdout=_claude_stdout(reply), stderr="")

    return run


def test_dummy_provider_is_immediate_done_with_no_edits(tmp_path: Path) -> None:
    result = run_baseline_condition(
        HEALTH_ENDPOINT, tmp_path / "workdir", STARTER_REPO,
        provider_type="dummy", max_rounds=6,
    )
    assert result.rounds_used == 1
    assert result.success is False
    assert result.conflict_count == 0
    assert result.duplication_count == 0


def test_unsupported_provider_type_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        run_baseline_condition(
            HEALTH_ENDPOINT, tmp_path / "workdir", STARTER_REPO,
            provider_type="not-a-real-provider", max_rounds=1,
        )


def test_scripted_run_detects_conflict_and_duplication_on_shared_file(tmp_path: Path) -> None:
    """developer-1 writes a correct server, developer-2 accidentally breaks it in
    the same file (triggering a conflict), developer-1 fixes it back -- both
    ended up touching server.mjs (triggering duplication), and the task still
    succeeds since the final state on disk is the fixed version."""
    script = [
        ({"server.mjs": VALID_TWO_ENDPOINTS_SERVER}, "added /version and /time routes"),
        ({"server.mjs": BROKEN_SERVER}, "DONE"),
        ({"server.mjs": VALID_TWO_ENDPOINTS_SERVER}, "DONE"),
        (None, "DONE"),
    ]
    result = run_baseline_condition(
        TWO_ENDPOINTS, tmp_path / "workdir", STARTER_REPO,
        provider_type="claude", max_rounds=6, run=_scripted_run(script),
    )
    assert result.rounds_used == 2
    assert result.conflict_count >= 1
    assert result.duplication_count >= 1
    assert result.success is True, result.evidence
