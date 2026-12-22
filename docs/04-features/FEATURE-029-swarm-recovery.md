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
- Only a contiguous topological prefix of policy-accepted tasks is reused.
- The kernel recalculates policy acceptance instead of trusting the persisted boolean.
- Each reused result must match the SHA-256 bound into its evaluation and retain the complete expected
  kernel-evidence set.
- Explicit future manifest/event schema versions are rejected; missing version fields are read as v2.0
  schema version 1.
- Reused task inference is never called again.
- New events and inference artifacts continue their existing sequence.

## Supported recovery points

- provider/process failure before a pending task result is persisted;
- failure after one or more tasks are fully accepted;
- failure before or during CEO synthesis when every task is accepted.

## Rejected states

- no valid plan;
- result without evaluation, or evaluation without result;
- corrupt or mismatched task/agent identifiers;
- a non-policy-accepted persisted evaluation;
- an accepted task after an incomplete task;
- completed run, corrupt event journal, incompatible provider/model/policy.

These states are rejected instead of guessed. Later increments may add a transaction marker that makes
more partial states safely replayable.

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
