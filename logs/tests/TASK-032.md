# TASK-032 test evidence

- Date: 2026-12-22; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-032-provider-health`
- `pytest -o addopts=""`: **244 passed**; `pytest experiments/tests`: **22 passed**
- New `tests/clubs/test_swarm_health.py` (9 tests): read-only single GET, `:latest` matching, missing model hint,
  unreachable/timeout/HTTP error, garbage and oversized payloads fail closed, non-http(s) schemes rejected before
  fetch, doctor exit codes, run/resume fail fast without creating a run, `--skip-preflight`.
- Existing CLI tests gained an autouse fixture so they never touch the network.
- Manual: `club swarm doctor` against a stopped local Ollama exits 1 with a hint; `--base-url file:///etc` is rejected.
