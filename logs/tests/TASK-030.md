# TASK-030 test evidence

- Date: 2026-12-22; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-030-run-lock-budgets`
- `pytest -o addopts=""`: **225 passed**; `pytest experiments/tests`: **22 passed**
- New `tests/clubs/test_swarm_locking.py` (8 tests): exclusivity/release, stale-lock recovery, no stealing from
  other host/garbage, release on success and failure, resume refused under live lock without mutation,
  latency recording, inference budget, run-time budget (fake clock). No live provider used.
