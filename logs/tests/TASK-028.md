# TASK-028 test evidence

## Environment

- Date: 2026-12-21
- OS: Windows 11
- Python: CPython 3.12.12 in `.venv`
- Hardware target: Ryzen 7 5800X, RTX 4060 Ti 8 GB, 32 GB RAM
- Branch: `agent/architect/TASK-028-swarm-vertical-slice`

## Automated regression

Command:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Expected: existing v1 workflows and new v2 swarm tests pass.

Actual: **199 passed, exit 0**.

Command:

```powershell
.venv\Scripts\python.exe -m pytest -q experiments/tests
```

Expected: experimental control-plane harness remains compatible.

Actual: **22 passed, exit 0**.

Additional checks:

- `python -m compileall -q src`: pass;
- `git diff --check`: pass;
- `club --version`: `2.0.0`;
- TASK-028 JSON Schema validation: pass;
- focused swarm suite after review fixes: 15/15 passed.

## Live Ollama evidence

Model inventory confirmed `qwen3:8b` was already installed. No model was downloaded.

1. Initial run completed technically but hallucinated architecture because the mission contained no
   source context. This is recorded as negative evidence.
2. Hardened score-gate run failed closed after inconsistent `accepted: true, score: 0.0` assessments.
3. Final run `RUN-20261221T223149-2d348439` completed in about 205 seconds with two agents, two tasks,
   one bounded revision, eight inference calls, 20 ordered events, and policy score 0.85 for both task
   records. The final recommendations remained model-generated and not independently verified.

See `docs/03-delivery/SWARM_V2_DEMO.md` for commands, results, and interpretation.

## Independent review

- Architecture/security: approved after timeout/resource authority and best-effort event forwarding fixes.
- Test/reliability: approved after the same blockers plus structured-repair and fault-injection coverage.
- Residual limitation: timeout cancellation is a behavioral backend contract; Ollama enforces it through
  the HTTP client, while future backends must honor the protocol.
