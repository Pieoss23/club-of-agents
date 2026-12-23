# Club of Agents 2.0 roadmap

## Product thesis

CoA 2.0 will not win by claiming more agents, autonomous intelligence, memory, DAGs, or local-model
support. Mature frameworks already provide those features. Its defensible direction is a small,
repository-native control plane where model output is inspectable input to a deterministic kernel:

> The model proposes. The kernel constrains, records, and verifies.

The target user is a developer or small team that needs repeatable multi-agent work on consumer
hardware without first operating a server, database, container stack, or cloud control plane.

## V2.0 — bounded text swarm

- `club swarm run <mission>` with Ollama.
- CEO strategy, dynamic roster of two to five specialists, and structured task plan.
- Strict plan schema and validated dependency DAG.
- Sequential resource manager with one inference at a time.
- Run-scoped agent memory and dependency-result sharing.
- Bounded review/revision and CEO synthesis.
- Filesystem manifest, plan, prompts, responses, results, assessments, evidence, events, and final output.
- Simulated-provider unit, integration, and CLI tests.
- Explicitly no task tools, shell execution, autonomous code changes, database, or external agent framework.

Exit criteria: deterministic tests pass on Python 3.12; an already-installed Ollama model completes the
documented demo; v1 CLI regressions remain green.

## V2.1 — recovery and operational hardening

- Implemented in TASK-029: resume a failed/interrupted run with a validated plan, reusing an accepted
  task prefix and preserving event/inference sequencing.
- Implemented in TASK-029: read-only `swarm list`, `swarm show`, and `swarm events` commands.
- Implemented in TASK-029: manifest/event schema version 1 with backward reading of v2.0 artifacts.
- Implemented in TASK-030: per-run writer lock with same-host stale-lock recovery, per-inference latency
  accounting, and optional run-time / inference-count budgets.
- Implemented in TASK-033: cooperative and operator (Ctrl+C) cancellation with a resumable `cancelled` status.
- Token accounting and crash-safe cancellation.
- Journal/manifest integrity hashes or signatures and migration tooling beyond schema version 1.
- Implemented in TASK-031: deterministic structured-output extraction and a bounded, field-specific repair prompt.
- Implemented in TASK-032: read-only provider diagnostics (`swarm doctor`) and run/resume preflight.
- Configurable ready-queue scheduling while preserving the default concurrency of one.
- Implemented in TASK-034: partially evaluated, stale, and rejected tasks are re-executed on resume with archived evidence; lock takeover is race-free.
- Future recovery work: broader artifact signatures and continuing (not repeating) a partially evaluated task.

## V2.2 — evaluation and evidence

- Pluggable deterministic evaluators for schema, files, tests, and domain oracles.
- Evidence provenance, hashes, timestamps, and reproducible verification recipes.
- Human approval gates for risky transitions.
- Benchmark suite measuring completion, policy violations, recovery, duplication, latency, and VRAM/RAM.
- Comparison against prompt-only baselines and selected maintained frameworks.

## V2.3 — controlled tools

- Deny-by-default tool registry with typed inputs/outputs and capability grants.
- Sandboxed read-only tools first; write tools only through explicit policy and human approval.
- MCP client integration behind the tool boundary.
- Per-agent and per-task tool allowlists, rate limits, audit, and redaction.

## V2.4 — provider and runtime portability

- Generic OpenAI-compatible inference backend.
- llama.cpp backend.
- Paddock integration if its runtime contract remains compatible.
- Provider routing by capability and resource budget without changing scheduler semantics.
- Optional remote workers while retaining a fully local baseline.

## V2.5 — repository work orchestration

- Task-scoped worktree execution using the existing path-policy and verification gates.
- Change proposals separated from application.
- Independent test and review evidence before integration.
- Conflict-aware scheduling and interface freeze contracts.

This phase must not weaken the v2.0 text-only security baseline; code-writing agency is an explicit,
separately reviewed capability.

## Claims and measurement

Claims allowed now:

- local-first baseline with no database or framework service;
- inspectable repository/filesystem artifacts;
- kernel-validated plan and DAG;
- explicit separation between model assessment and evidence;
- configurable, enforced inference concurrency;
- text-only deny-by-absence tool surface.

Claims requiring benchmark evidence:

- greater reliability, lower cost, better coordination, faster recovery, or lower hardware use than
  another framework;
- superior output quality or scalability;
- unique auditability, memory, local inference, or policy support.

See `reports/CoA 2 vantaggio competitivo.md` for the sourced competitive analysis.
