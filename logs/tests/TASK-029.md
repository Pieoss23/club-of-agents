# TASK-029 test evidence

## Environment

- Date: 2026-12-22
- OS: Windows 11
- Python: CPython 3.12.12 in `.venv`
- Branch: `agent/runtime/TASK-029-swarm-recovery-inspection`
- No live provider was contacted; all inference uses fake backends.

## Automated regression

| Command | Result |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest -o addopts="" ` | **217 passed** |
| `.venv\Scripts\python.exe -m pytest -o addopts="" experiments/tests` | **22 passed** |
| `.venv\Scripts\python.exe -m pytest tests/clubs/test_swarm_*.py` | **33 passed** |
| `python -m compileall -q src` | pass |
| `git diff --check` | pass |

## Acceptance evidence

- AC-1: `test_swarm_inspection_commands_are_read_only` (byte-identical run dir after list/show/events),
  `test_swarm_show_supports_failure_before_plan`.
- AC-2: `test_failed_run_resumes_without_replaying_accepted_task` (fault injection after T1),
  `test_synthesis_failure_reuses_all_tasks_and_only_retries_synthesis`, `test_swarm_resume_command_uses_persisted_model_and_policy`.
- AC-3: completed run, partial result/evaluation, policy change, tampered result digest, forged policy
  acceptance, missing digest, incomplete kernel evidence, manifest/directory mismatch, symlinked runs root.
- AC-4: contiguous event sequence after resume; v2.0 artifacts without `schema_version` readable; future
  manifest/event versions rejected.
- AC-5: suites above, Python 3.12, no live provider.
- AC-6: `docs/04-features/FEATURE-029-swarm-recovery.md`, `docs/cli/commands.md`, `docs/03-delivery/SWARM_V2_DEMO.md`.
