# FEATURE-029 — swarm recovery and inspection

## Purpose

Make persisted CoA 2.0 runs operationally useful after process/provider failure and inspectable without
contacting an LLM.

## Commands

```powershell
club swarm list
club swarm show RUN-20261222T120000-abcd1234
club swarm events RUN-20261222T120000-abcd1234
club swarm events RUN-20261222T120000-abcd1234 --type task.completed
club swarm resume RUN-20261222T120000-abcd1234
```

`list`, `show`, and `events` are read-only. `resume` uses the provider/model and policy persisted by the
original run; for this increment the public CLI resumes Ollama runs only.

## Recovery invariants

- The run ID must pass the same containment policy as a new run.
- Manifest, policy, plan, results, and evaluations are treated as untrusted input and schema-validated.
- Manifest ID must match its directory.
- Event sequence must be contiguous and all events must belong to the run.
- Completed runs cannot be resumed.
- Provider, model, and policy cannot change during resume.
- Only a contiguous topological prefix of verified, policy-accepted tasks is reused; the first task that is
  not reusable and every later task are re-executed (TASK-034).
- The kernel recalculates policy acceptance instead of trusting the persisted boolean.
- Each reused result must match the SHA-256 bound into its evaluation and retain the complete expected
  kernel-evidence set.
- Explicit future manifest/event schema versions are rejected; missing version fields are read as v2.0
  schema version 1.
- Reused task inference is never called again.
- New events and inference artifacts continue their existing sequence.

## Supported recovery points

- interruption or failure at any inference, including during task evaluation (the task is re-executed);
- failure after one or more tasks are fully accepted;
- failure before or during CEO synthesis when every task is accepted;
- a task rejected after all its iterations (re-executed with a fresh iteration budget);
- a result modified after evaluation (never reused; re-executed).

Re-execution archives the superseded artifacts under `tasks/<id>/superseded/NNN-result.json` and
`NNN-evaluation.json` (one batch number = highest existing number + 1, never overwriting) and emits
`task.invalidated {task_id, reason, archived}` **before** any file moves, so a crash cannot lose the audit event
(a resume after such a crash emits it again, which is accurate). Every task after the first
non-reusable one is re-executed too, so no task is accepted against a stale dependency result.

## Rejected states (fail closed)

- no valid plan;
- unreadable or schema-invalid task artifacts;
- mismatched task/agent identifiers;
- a persisted policy decision that differs from the kernel's recomputation (forged acceptance);
- an incomplete kernel-evidence set, or a legacy evaluation without a result digest;
- completed run, corrupt event journal, incompatible provider/model/policy.

Corruption is rejected instead of guessed; a missing, stale, or rejected evaluation is not corruption and
is re-executed.

The result digest detects an evaluation/result mismatch but is not an authenticated signature. A local
actor able to rewrite both artifacts coherently remains outside the current single-user filesystem threat
model; signed journals remain roadmap work.

## Security and concurrency

Inspection never invokes inference. Resume preserves the original no-tool execution boundary. Run paths
remain contained below `.clubs/swarm/runs/<run-id>`; symlink or junction run roots are rejected. Since TASK-030 a `.lock` file
refuses concurrent run/resume writers (see `docs/04-features/FEATURE-030-run-lock-budgets.md`).

## Tests

Fault injection fails the provider after T1, then resumes with a new backend. The test verifies that T1
is not replayed, T2 receives T1 context, the same run directory completes, and event/inference sequences
remain contiguous. Additional tests cover corrupt events, old schema compatibility, partial artifacts,
completed runs, CLI resume, tampered results, forged policy acceptance, future schema versions, symlink
escape, and byte-identical read-only inspection.
