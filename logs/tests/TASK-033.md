# TASK-033 test evidence

- Date: 2026-12-23; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-033-cancellation`
- `pytest -o addopts=""`: **250 passed**; `pytest experiments/tests`: **22 passed**
- New `tests/clubs/test_swarm_cancellation.py` (6 tests): Ctrl+C marks cancelled/releases lock/ends with run.cancelled,
  resume after cancel reuses accepted task with contiguous sequences, cooperative cancel stops before next inference,
  cancel during resume stays resumable, failures remain `failed`, CLI exit 130 with resume hint.
- Fake backends now re-raise `BaseException` so KeyboardInterrupt can be injected.
- Mutation check: disabling `_check_cancelled` made the cooperative-cancel test fail.
- Not tested manually: a real Ctrl+C against a live Ollama on Windows (see limits).
