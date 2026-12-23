# CoA 2.0 Ollama demo and verification

## Prerequisites

- Windows 11 and Python 3.12;
- an initialized club repository containing `.clubs/club.yaml`;
- Ollama running locally;
- an already-installed model. The reference machine has `qwen3:8b` available.

No model download is part of this demo.

## Environment

From the repository worktree:

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e '.[dev]'
.venv\Scripts\club.exe --version
.venv\Scripts\club.exe validate --path .
ollama list
```

## Reproducible mission

```powershell
.venv\Scripts\club.exe swarm run `
  "Dato un sistema CLI Python local-first con CEO, DAG validato dal kernel, Ollama, stato JSON su filesystem, concorrenza 1 e nessun tool: proponi tre miglioramenti prioritari" `
  --model qwen3:8b `
  --path .
```

Expected behavior:

1. the CLI announces Ollama and concurrency one;
2. the CEO proposes two to five logical agents and a typed DAG;
3. tasks execute in dependency order;
4. rejected results may receive at most one revision with the default policy;
5. the CLI prints a final synthesis and the absolute run artifact directory.

## Inspecting evidence

```powershell
$run = Get-ChildItem .clubs\swarm\runs -Directory |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1

Get-Content "$($run.FullName)\manifest.json"
Get-Content "$($run.FullName)\plan.json"
Get-Content "$($run.FullName)\events.jsonl"
Get-Content "$($run.FullName)\final.md"
```

For each task inspect both `result.json` and `evaluation.json`. An `accepted: true` value is a model
assessment. The adjacent `kernel_evidence` contains only observations actually made by Python, while
`test_evidence` remains empty in this text-only increment.

`final.json` marks the synthesis `independently_verified: false`; a completed run is evidence of a valid
orchestration lifecycle, not proof that every final recommendation is factually correct.

## Automated verification

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest -q experiments/tests
```

These commands use simulated inference and do not require Ollama.

## Current limitations

- A live run can take several minutes because planning, each specialist result, each evaluation, and
  synthesis are separate inference calls.
- The same model performs creation and review; independence is procedural, not model-level.
- A malformed response receives one repair attempt by default.
- Resume is limited to runs with a validated plan; it reuses digest-bound accepted tasks and re-executes the rest.
- Prompt and result files may contain sensitive mission data.
- The command performs no shell execution, repository editing, external browsing, or MCP tool calls.

## Observed reference run

The first live `qwen3:8b` smoke run completed on the reference machine in about 127 seconds with two
agents, two tasks, six inference calls, and 17 ordered events. It proved end-to-end execution and
persistence, but it was **not a semantic success**: the underspecified mission asked for a CoA
architecture analysis without supplying architecture context, and the model invented a control hub,
data-ingestion layer, and database. Its first assessment also returned `accepted: true` with score `0.0`.

That result led to two hardening changes:

- evaluation now receives mission and dependency context and must reject unsupported material claims;
- kernel policy computes `policy_accepted` separately and rejects approvals below the minimum score.
- the evaluation example uses a verdict-consistent score so small local models do not copy `0.0` into
  otherwise positive assessments.

The reference command above is therefore intentionally self-contained. This does not solve factual
grounding for external documents; read-only evidence ingestion and independent evaluators remain roadmap
work. The original run is documented as negative evidence rather than presented as a quality claim.

A second run then demonstrated the fail-closed score gate: two `accepted: true, score: 0.0` assessments
were rejected and the manifest ended in `failed`. After correcting the misleading JSON example while
retaining the kernel threshold, a third run completed in about 205 seconds:

- run `RUN-20261221T223149-2d348439`;
- two logical agents and two tasks;
- one bounded revision of T1;
- eight inference calls and 20 ordered events;
- both final task records had `policy_accepted: true` at score `0.85`;
- `test_evidence` remained empty.

The final recommendations were more disciplined and labeled speculative savings, but still included
generic optimizations not demonstrated against the actual repository. The correct interpretation is:
orchestration and policy passed; factual applicability was not independently verified.

## Troubleshooting

- `connection refused`: start Ollama and confirm `http://localhost:11434` is reachable.
- `model not found`: choose a model shown by `ollama list`; do not rely on the legacy `llama3.1` default.
- `Swarm failed: ... cycle`: the CEO plan was rejected by the kernel; inspect `manifest.json` and inference logs.
- repeated assessment rejection: inspect task evaluation findings and use a stronger installed model or a
  narrower mission.

## Inspecting and resuming a run

```powershell
.venv\Scripts\club.exe swarm list --path .
.venv\Scripts\club.exe swarm show RUN-... --path .
.venv\Scripts\club.exe swarm events RUN-... --type run.failed --path .
.venv\Scripts\club.exe swarm resume RUN-... --path .
```

Resume is appropriate when a provider/process failure occurred before the current task result was
persisted. It reuses fully accepted tasks and writes into the same run directory. It intentionally refuses
completed runs, missing plans, incompatible model/policy, corrupt journals, and corrupt or forged task
artifacts. Tasks that were interrupted mid-evaluation, are stale, or were rejected are re-executed (the old
files are kept under `tasks/<id>/superseded/` and `task.invalidated` events explain why). A second concurrent resume is refused while the first holds `.lock`; a lock orphaned by a crashed local process
is recovered automatically.
