# TASK-028 handoff — CoA 2.0 swarm vertical slice

## Outcome

CoA now exposes `club swarm run MISSION` backed by Ollama. A CEO proposes a typed plan; the Python kernel
validates policy and DAG constraints, creates temporary logical agents, schedules text tasks, supplies
direct dependency results, performs bounded assessment/revision, synthesizes the final response, and
persists a complete run dossier.

## Principal changes

- new `clubs.swarm` control plane with explicit manager, scheduler, policy, evaluation, inference,
  resource, storage, and orchestration boundaries;
- package version 2.0.0 and backward-compatible `swarm` CLI group;
- run-local JSON/JSONL/Markdown persistence and best-effort legacy event forwarding;
- strict separation of model assessment, policy acceptance, kernel observations, and test evidence;
- no tool, shell, repository-write, database, or external framework surface;
- technical guidance, architecture, ADR, roadmap, live demo, limitations, and competitive research.

## Verification

- 199/199 core tests passed on Python 3.12;
- 22/22 experiment tests passed;
- live `qwen3:8b` run completed and negative runs were retained as design evidence;
- independent architecture/security review approved;
- independent test/reliability review approved.

Detailed evidence: `logs/tests/TASK-028.md` and `logs/reviews/TASK-028.md`.

## Risks and rollback

The v2 namespace is additive. Rollback consists of removing the `swarm` CLI registration and
`src/clubs/swarm`; v1 workflows and persisted task formats were not migrated. Local run directories are
ignored by Git and can be retained or removed independently.

Current risks include model hallucination without supplied evidence, slow local inference, sensitive
prompt persistence, lack of resume, and backend-cooperative cancellation. These are documented and mapped
to later roadmap increments.

## Integration state

No push, PR, merge into `main`, or model installation was performed. The work is ready for human review
on `agent/architect/TASK-028-swarm-vertical-slice` in `C:/dev/pi/club-of-agents-v2`.
