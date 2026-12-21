# ADR-001: Deterministic local-first swarm kernel

## Status

Accepted for the CoA 2.0 vertical slice.

## Context

The v1 provider protocol combines model judgment with workflow mutations. CoA 2.0 needs dynamic agents,
dependency scheduling, resource limits, recovery-oriented persistence, and evidence-aware evaluation.
Allowing the LLM to own those transitions would make policy probabilistic and runs difficult to inspect.

## Decision

Introduce a Python control plane under `clubs.swarm` and a narrow inference interface. The model may
propose a plan and produce text, but Python owns:

- typed validation;
- DAG validation and ordering;
- policy and iteration limits;
- inference concurrency;
- state transitions;
- persistence and ordered events;
- the distinction between assessments and evidence.

The baseline persists JSON, JSONL, and Markdown on the filesystem. It introduces no database, daemon,
container, or external multi-agent framework. Swarm agents have no tools.

## Consequences

- Runs remain inspectable and portable, including after process exit.
- Tests can replace inference with a deterministic fake.
- Local models cannot bypass control-plane limits through prompt output.
- The initial implementation is sequential and single-process.
- Crash recovery, parallel scheduling, and controlled tools require later increments.
