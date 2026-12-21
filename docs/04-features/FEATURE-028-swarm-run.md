# FEATURE-028 — bounded swarm run

## Purpose

Execute a text mission through a CEO-led set of temporary specialists while keeping resource use,
dependencies, state transitions, and persistence under deterministic Python control.

## Public interface

```powershell
club swarm run "Analyze this architecture and propose improvements" --model qwen3:8b
```

The command operates on an initialized club containing `.clubs/club.yaml` and stores artifacts under
`.clubs/swarm/runs/<run-id>/`.

## Behavior

1. The CEO returns a typed strategy, two-to-five-agent roster, and task DAG.
2. The kernel rejects invalid identifiers, references, limits, assignments, or cycles.
3. Tasks execute in stable topological order using the same inference backend.
4. Direct dependency results are supplied to dependent tasks.
5. A model reviewer assesses each result. The kernel also enforces a minimum score; rejected or
   internally inconsistent assessments trigger bounded revision feedback.
6. Kernel observations and model assessment are persisted separately.
7. The CEO synthesizes accepted results into the final answer.

## Security boundary

Swarm task contracts contain no tool field. Agents cannot run commands, edit files, invoke MCP, or
perform network actions. Only the configured inference backend is contacted by the kernel. Output paths
are derived from a kernel-generated run ID and validated task/agent identifiers.

## Failure modes

- unavailable or timed-out inference backend;
- malformed structured output after the repair budget;
- invalid plan or cyclic DAG;
- result rejected after the iteration budget;
- filesystem persistence failure.

All failures transition the manifest to `failed` and append a terminal event when persistence remains
available.

## Observability and data

Every prompt and response is retained in the run directory. Events carry a run-local sequence and
`run_id` and are also forwarded to the existing shared event journal. This can contain mission content
and model output; run directories must therefore be treated as potentially sensitive.

The run-local journal is authoritative. Global forwarding failures are recorded locally and do not
change the mission outcome. `final.json` explicitly marks the CEO synthesis as model-generated and not
independently verified.

## Tests

Automated tests use a scripted fake backend. They cover DAG validation, context propagation, persistence,
bounded revision, resource concurrency, failures, and the CLI. Live Ollama is a separately documented
manual smoke test.
