# CoA 2.0 swarm engine architecture

## Scope

This document defines the first CoA 2.0 control-plane increment. It coexists with the v1 task/worktree
workflow and adds a single-process, text-only swarm runner optimized for Windows, Ollama, and consumer
hardware.

## Governing principle

LLMs supply semantic decisions and content. They do not own execution authority. The Python kernel
validates every model-produced control structure before it can affect state.

```mermaid
flowchart TD
    CLI[club swarm run] --> Engine[Swarm Engine]
    Engine --> CEO[CEO planning inference]
    CEO --> Plan[Typed CEO plan]
    Plan --> Policy[Policy Engine]
    Plan --> DAG[DAG Validator]
    Policy --> Scheduler[Task Scheduler]
    DAG --> Scheduler
    Scheduler --> Manager[Swarm Manager]
    Manager --> Router[Inference Router]
    Router --> Resources[Resource Manager]
    Resources --> Ollama[Ollama]
    Scheduler --> Eval[Evaluation Engine]
    Eval --> Scheduler
    Scheduler --> Synthesis[CEO synthesis]
    Engine --> Store[(Run Store)]
    Engine --> Events[Event Bus]
```

## Components

| Component | Responsibility | Authority |
|---|---|---|
| CEO Agent | Propose strategy, roster, task graph; assess results; synthesize | Semantic proposal only |
| Swarm Engine | Coordinate the run and terminal failure handling | Run lifecycle |
| Swarm Manager | Materialize run-scoped logical agent profiles and memory | Temporary roster state |
| DAG Validator | Validate references, self-dependencies, duplicates, and cycles | Reject invalid plans |
| Task Scheduler | Execute stable topological order and deliver direct dependencies | Task readiness |
| Inference Router | Present a provider-neutral completion boundary | Backend selection |
| Resource Manager | Bound simultaneous inference leases | Resource admission |
| Run Store | Persist run artifacts atomically where replacement is required | Durable state |
| Event Bus | Record ordered run events and forward correlated global events | Audit trail |
| Policy Engine | Enforce agents, tasks, assignments, retries, iterations, timeout, concurrency | Hard limits |
| Evaluation Engine | Store model assessment separately from observed/test evidence | Review record, not truth |

The vertical slice implements Swarm Manager, Scheduler, Policy, and Evaluation behavior inside the
`SwarmEngine` module while preserving their contracts as separable responsibilities. Later increments
can split these classes without changing persisted models.

## Control flow

```mermaid
sequenceDiagram
    participant U as User
    participant K as Python kernel
    participant L as Ollama model
    participant F as Filesystem

    U->>K: mission
    K->>F: manifest + policy
    K->>L: CEO planning prompt
    L-->>K: proposed JSON plan
    K->>K: schema + policy + DAG validation
    K->>F: plan + agent profiles
    loop stable topological tasks
        K->>F: task input + dependency results
        K->>L: bounded specialist prompt
        L-->>K: textual result
        K->>F: result
        K->>L: assessment prompt
        L-->>K: model assessment JSON
        K->>F: assessment + separate kernel evidence
    end
    K->>L: CEO synthesis prompt
    L-->>K: final answer
    K->>F: final output + completed manifest
    K-->>U: answer + artifact path
```

## Typed plan contract

A plan contains:

- one strategy;
- two to five unique logical agents;
- one or more bounded textual tasks;
- an existing assigned agent for every task;
- explicit task dependencies;
- a description of expected output.

Pydantic models reject extra fields. In particular there is no tool or command field. The policy layer
additionally requires every created agent to receive work and limits tasks per run and agent.

## Scheduling and resources

The scheduler computes a stable topological order, using task IDs to break ties. Ready tasks are currently
executed sequentially. The Resource Manager still enforces a semaphore so concurrency is an explicit,
tested policy rather than an accidental property of the loop. The initial value is one, appropriate for
an 8 GB GPU running one local model.

## Memory and context

Memory is run-scoped and append-only per logical agent. It records creation, delivered task/dependency
context, output, and model assessment. A dependent task receives only the persisted results of its direct
dependencies, avoiding an unbounded global transcript. Task results remain shared artifacts in the run.

No vector database or semantic retrieval is introduced in v2.0.

## Evaluation and evidence boundary

An evaluation record has three independent sections:

1. `model_assessment`: accepted, score, findings, and rationale returned by the LLM;
2. `policy_accepted` and `policy_reasons`: the kernel decision after enforcing the minimum score;
3. `kernel_evidence`: facts observed by Python, such as schema acceptance, dependency delivery, inference
   completion, and artifact persistence;
4. `test_evidence`: empty for the text-only slice, reserved for later deterministic evaluators.

Kernel policy may use the declared model assessment to request a bounded revision, but it never relabels
that assessment as a test result.

## Persistence

```text
.clubs/swarm/runs/<run-id>/
├── manifest.json
├── policy.json
├── plan.json
├── events.jsonl
├── inference/<sequence>-<purpose>.json
├── agents/<agent-id>/profile.json
├── agents/<agent-id>/memory.jsonl
├── tasks/<task-id>/input.json
├── tasks/<task-id>/result.json
├── tasks/<task-id>/evaluation.json
├── final.json
└── final.md
```

JSON snapshots use temporary-file replacement. JSONL files are single-writer in this increment. Manifest
and events use schema version 1, and each accepted evaluation binds the canonical task result with SHA-256.
Later increments will add journal/manifest signatures, stale-lock handling, and broader resume semantics.

### Recovery and inspection

`RunRepository` is the validated read boundary for persisted artifacts. It opens only kernel-valid run
identifiers, validates manifest/run identity and contiguous event sequencing, and parses plans, policies,
results, and evaluations back through their strict Pydantic contracts.

Resume is deliberately fail-closed:

1. reject a completed run;
2. require the same provider, model, and exact persisted policy;
3. require a valid plan and event journal;
4. reuse only a contiguous topological prefix of fully verified tasks (result and evaluation present,
   result SHA-256 matches the evaluation, kernel policy accepts it);
5. recompute the policy decision, verify its persisted reasons, and require the full kernel-evidence set;
6. fail closed on corruption signals: unreadable artifacts, mismatching identifiers, forged policy
   decisions, incomplete evidence sets, and legacy evaluations without a digest;
7. re-execute the first task that is not reusable (missing or stale evaluation, modified result, or an
   evaluation rejected by policy) and every later task, because their dependency inputs may change.
   Superseded `result.json`/`evaluation.json` are moved to `tasks/<id>/superseded/NNN-*` and a
   `task.invalidated` event records the reason, so no evidence is destroyed;
8. reopen the existing store, continue event and inference sequence numbers, emit `run.resumed`, mark
   reused tasks `task.reused`, and execute the remaining suffix (a re-executed task gets a fresh
   iteration budget).

This supports interruption at any inference point (including during evaluation) and failure during final
synthesis. Inspection commands never open an inference backend and are tested not to alter run bytes.

## Provider compatibility

`InferenceBackend.complete(prompt, timeout_seconds=...) -> str` is intentionally smaller than the v1 `Provider` lifecycle.
Ollama is first and reuses the existing OpenAI-compatible HTTP client. OpenAI-compatible APIs, llama.cpp,
and Paddock can implement the same boundary. MCP belongs behind a future tool registry, not inside the
inference interface.

The kernel supplies the deadline on every call and rejects a backend whose declared timeout or Resource
Manager concurrency exceeds policy.

## Compatibility

- Existing commands and provider adapters remain available.
- Existing `club.yaml` format remains version 1 for this slice.
- The new runtime uses a distinct `.clubs/swarm/` namespace.
- Automated provider tests remain network-free.

## Known limitations

- Resume requires a persisted validated plan. Partially evaluated tasks are re-executed, not continued;
  an interrupt that lands between two file writes is also re-executed, never trusted.
- No streaming or token accounting.
- No context-window/token budgeting yet; a character cap is enforced after the backend returns its response.
- One process and one inference at a time.
- Evaluation quality is constrained by the same model unless future routing selects an independent model.
- Full prompts and outputs are persisted without redaction.
- Ollama structured output is prompted and validated rather than requested through a provider-native JSON schema.
- Logical agents do not execute tools or change external state.
- A `.lock` file (exclusive create; pid/host/time) serializes `run` and `resume` per run. A lock left by a dead
  process on the same host is recovered; locks from other hosts or unreadable locks are never stolen and
  need manual removal. It is advisory for cooperating CoA processes, not a defense against a hostile local actor.
- Optional `max_run_seconds` (per process invocation) and `max_inferences` (per run, across resumes) budgets are
  checked before each inference; an in-flight inference is not interrupted. No token accounting yet.
- `final.json` labels the CEO synthesis `independently_verified: false`; task acceptance does not prove
  that the synthesis introduced no new claims.

The run-local event journal is authoritative. Forwarding to the legacy global journal is best-effort; a
global lock or I/O failure creates an `event.forwarding_failed` local event and cannot abort the run.
