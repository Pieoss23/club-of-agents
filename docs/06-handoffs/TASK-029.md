# TASK-029 handoff — swarm recovery and run inspection

## Outcome

CoA 2.0 runs can be inspected without inference (`club swarm list|show|events`) and a failed or
interrupted Ollama run can be resumed (`club swarm resume RUN_ID`) in the same run directory.

## Principal changes

- `clubs.swarm.repository.RunRepository`: validated read boundary (manifest identity, contiguous event
  sequence, strict plan/policy/result/evaluation parsing, symlink/junction rejection).
- `SwarmEngine.resume`: fail-closed; same provider/model/exact policy; reuses a contiguous topological
  prefix of policy-accepted tasks, emits `run.resumed` / `task.reused`, continues event and inference sequences.
- Each evaluation now binds the task result with a SHA-256 (`result_sha256`); resume recomputes policy
  acceptance and requires the full kernel-evidence set.
- Manifest and events carry `schema_version: 1`; artifacts without it are read as v2.0.
- Documentation: feature doc, commands, architecture, demo, engine doc, roadmap.

## Verification

217 core + 22 experiment tests pass on Python 3.12 (details in `logs/tests/TASK-029.md`).
Independent reviews have **not** been run yet; `logs/reviews/TASK-029.md` is intentionally absent.

## Risks and rollback

- No cross-process writer lock: two concurrent resumes of one run are unsupported.
- The digest detects mismatch but is not a signature.
- (Superseded by TASK-034) a result persisted without its evaluation is now re-executed on resume.
- Rollback: remove the three inspection/resume commands, `repository.py`, and `SwarmEngine.resume`;
  `schema_version` and `result_sha256` fields are additive and optional on read.

## Integration state

No push, PR, or merge performed. Ready for review on
`agent/runtime/TASK-029-swarm-recovery-inspection` in `C:/dev/pi/club-of-agents-v2-1`.
