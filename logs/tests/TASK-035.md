# TASK-035 test evidence

- Date: 2026-12-23; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-035-review-fixes`
- `pytest -o addopts=""`: **271 passed**; `pytest experiments/tests`: **22 passed**
- New tests (7): lock fallback without hard links, stale takeover without hard links, uncreatable lock -> RunLockedError,
  resume reports it as SwarmError without inference, archive numbering after gaps keeps evidence, fresh plan skips taken
  numbers, invalidation event durable before files move (crash injected in `apply_archive`, then a clean resume).
- Mutation checks (each made a test fail, then reverted): `count+1` numbering; no hard-link fallback; event emitted after move.
- Not tested: a real FAT/SMB volume (hard-link refusal is simulated by patching `os.link`).
