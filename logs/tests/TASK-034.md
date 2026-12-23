# TASK-034 test evidence

- Date: 2026-12-23; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-034-resume-rerun-lock-hardening`
- `pytest -o addopts=""`: **264 passed**; `pytest experiments/tests`: **22 passed**
- Defects reproduced before fixing (scratchpad script): resume after Ctrl+C during evaluation -> "ambiguous partial"
  error; takeover race -> both locks held.
- New `tests/clubs/test_swarm_resume_rerun.py` (6): Ctrl+C during evaluation resumes; retry-iteration crash with
  stale evaluation; rejected task re-run with fresh budget; downstream tasks invalidated and not fed the stale result;
  no events for unstarted tasks; corruption still fails closed without mutation.
- Updated engine tests: partial result and modified-result cases now assert re-execution + archive + events.
- Locking tests (+6): deterministic race loser, 12-thread race (exactly one winner), token-checked release,
  unreadable lock grace, takeover mutex fresh/stale, atomic complete publication.
- Health (+1): `http.client` errors and credential redaction. Structured (+1): adversarial inputs bounded < 2 s.
- Mutation check: removing the identity re-verification under the takeover mutex fails the race test.
- Not tested: a real multi-process race on Windows; a real Ctrl+C against a live Ollama.
