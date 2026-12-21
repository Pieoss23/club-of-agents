# CoA repository agent guide

## Authority and startup

`MASTER_CONTRACT.md` is authoritative. Before changing the repository, an agent must:

1. inspect Git status and active task contracts;
2. work in a dedicated worktree and `agent/<role>/<task-id>-<slug>` branch;
3. load the assigned task JSON and stay inside `allowed_paths`;
4. read the relevant architecture, feature, and decision documents;
5. preserve unrelated and untracked user changes.

No implementation work is performed directly on `main`. No agent pushes, merges, downloads models,
or expands tool permissions without explicit human authorization.

## CoA 2.0 architecture

CoA 2.0 is a local-first orchestration kernel. The responsibility boundary is strict:

- LLMs propose plans, specialist output, reviews, and synthesis.
- Python validates schemas and DAGs, enforces policy and resource limits, controls state transitions,
  persists artifacts, and decides whether execution may continue.
- A model assessment is never represented as test evidence.
- The initial swarm slice is text-only: no shell, code edits, MCP tools, or arbitrary side effects.

The v1 provider-driven workflow under `src/clubs/adapters/` remains supported. The v2 swarm kernel
lives under `src/clubs/swarm/`; do not route v2 execution through agentic coding providers.

## Implementation rules

- Prefer typed Pydantic contracts with `extra="forbid"` at model-control boundaries.
- Keep provider APIs behind the inference boundary.
- Validate all model-produced identifiers, references, limits, and transitions in Python.
- Persist run state under `.clubs/swarm/runs/<run-id>/` using repository-readable JSON, JSONL, and Markdown.
- Maintain ordered, correlated events with a `run_id`.
- Keep filesystem writes scoped to the current run directory except for the shared event journal.
- Add safe defaults for configuration changes so initialized v1 clubs continue to validate.
- Do not add a database or multi-agent framework dependency without an accepted ADR.

## Verification

Use the isolated Python 3.12 environment when available:

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest -q experiments/tests
club validate --path .
```

Ollama demos must name an already-installed model explicitly. Automated tests use simulated inference
and must not contact a live provider.

## Documentation and handoff

Behavior, public CLI, persistence format, limitations, and security boundaries change together with
their documentation. Record exact commands and results; report failures as failures. Medium- and
high-risk work requires independent review before integration.

When the user types `/graphify`, follow the configured graphify skill instructions before other work.
