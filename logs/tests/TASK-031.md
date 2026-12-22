# TASK-031 test evidence

- Date: 2026-12-22; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-031-structured-repair`
- `pytest -o addopts=""`: **235 passed**; `pytest experiments/tests`: **22 passed**
- New `tests/clubs/test_swarm_structured.py` (10 tests): direct/fenced/embedded extraction, `<think>` handling
  (closed and unterminated), last-valid-wins over echoed example, string-aware trailing commas, concise errors,
  no invented candidates, bounded repair prompt, engine normalization event, engine repair prompt, repair budget.
- Mutation check: reverting last-valid-wins to first-valid made `test_last_valid_candidate_wins_over_echoed_example` fail.
