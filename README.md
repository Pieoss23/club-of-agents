# Clubs of Agents (`club`)

[![CI](https://github.com/Pieoss23/club-of-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/Pieoss23/club-of-agents/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-277-2ea44f)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Turn an ordinary Git repository into a multi-agent development environment: several agents work on the
same project, each isolated in its own worktree, coordinating through versioned files instead of a
database or an external service.

**The repository is the shared memory.** No database, no dashboard, no lock-in to a model vendor. Agents can
be Claude Code, Codex, a local model through Ollama, a shell script, or a fake adapter for tests.

## CoA 2.0: kernel-governed swarms

Version 2.0 adds a local-first, text-only swarm. A CEO agent proposes a strategy, temporary specialist agents,
and a dependency-aware task plan. A deterministic Python kernel then validates the DAG, enforces limits, runs
**one inference at a time**, and persists the whole run to disk. In short: *the model proposes; the kernel
constrains, records, and verifies.* The model decides content; it does not control permissions, resources, or
state transitions.

```powershell
club swarm doctor --model qwen3:8b                      # check Ollama is reachable and the model is installed
club swarm run "Analyze this architecture and propose improvements" --model qwen3:8b
club swarm list                                         # inspect persisted runs (no inference)
club swarm show RUN-...
club swarm events RUN-... --type task.invalidated
club swarm resume RUN-...                               # continue a failed, interrupted, or cancelled run
```

What the swarm kernel provides today:

- **Validated plans.** Strict schemas and a checked dependency DAG; bounded agents, tasks, retries, and
  iterations. Malformed model output is recovered deterministically (fenced blocks, `<think>` reasoning,
  trailing commas) before any repair prompt is spent.
- **Separated evidence.** Model judgments, kernel observations, and test evidence are distinct categories; the
  kernel recomputes policy acceptance instead of trusting what the model or a file claims.
- **Recoverable runs.** `resume` reuses tasks whose result and evaluation are verified (SHA-256 bound), and
  re-executes interrupted, stale, or rejected ones — archiving the superseded files and recording a
  `task.invalidated` event. Corrupt or forged artifacts are rejected, never guessed.
- **Operational controls.** Ctrl+C cancels cleanly (exit code 130, run stays resumable); a per-run lock refuses
  concurrent writers and recovers locks left by dead processes; optional run-time and inference-count budgets;
  per-inference latency accounting; a provider preflight before every run.
- **Inspectable artifacts.** Manifest, plan, prompts, responses, results, evaluations, and an ordered event
  journal under `.clubs/swarm/runs/<run-id>/`.

Scope and limits, stated plainly: this slice is **text-only** (no shell, repository edits, or external tools);
the same model both creates and reviews, so review independence is procedural, not model-level; prompts and
outputs are stored unredacted (treat run directories as sensitive); one process and one inference at a time;
artifacts are hash-bound but not cryptographically signed; there is no token accounting yet; and the swarm has
only been exercised against fake backends and short live runs, with no benchmark backing any superiority
claim. See the [v2 architecture](docs/02-architecture/SWARM_ENGINE_V2.md), the [roadmap](ROADMAP_V2.md), and
the [Ollama demo](docs/03-delivery/SWARM_V2_DEMO.md).

## Architecture at a glance

```mermaid
flowchart LR
    Human[Developer] --> CLI[club CLI]
    CLI --> Engine[Workflow engine]
    Engine --> Tasks[Versioned missions and tasks]
    Engine --> Bus[Filesystem message bus]
    Engine --> Runner[Agent runner]

    Runner --> Providers{Provider adapters}
    Providers --> Claude[Claude / Codex / Gemini]
    Providers --> APIs[OpenAI / OpenRouter]
    Providers --> Local[Ollama / shell / test doubles]

    Runner --> Worktrees[Isolated Git worktrees]
    Worktrees --> Changes[Commits and draft PRs]
    Tasks -. shared state .-> Worktrees
    Bus -. coordination .-> Runner
```

The repository is both the working environment and the persistent coordination layer: tasks, messages, and
the audit history stay inspectable with ordinary Git tools. The CoA 2.0 swarm sits beside this workflow
engine as a separate, text-only control plane (`src/clubs/swarm/`).

## What this project demonstrates

- **277 automated tests** (`python -m pytest -q`), plus 22 tests for the experimental harness
  (`pytest experiments/tests`).
- **Interchangeable providers.** Nine adapters — Claude, Codex, Gemini, OpenAI, OpenRouter, Ollama, shell, and two
  test doubles — behind one interface. The workflow engine does not know which model it is using.
- **Per-task isolation through Git worktrees.** Each task works in its own tree, so two agents never collide on
  the same file.
- **A filesystem message bus.** Agents communicate through versioned files, which makes the traffic inspectable,
  diffable, and restart-safe.
- **A state-transition engine** for the task lifecycle, with an audit log of every transition.
- **A complete CLI** built with Typer and Rich, installable as a package.

## Why

Getting several agents to collaborate on a codebase is easy to demo and hard to make reliable: agents overwrite
each other, lose context, and the coordination ends up in a service that becomes a single point of failure.
Here the coordination lives in the repository itself — the same thing the agents are already modifying, and
something a human can read with `git log`.

## Quickstart

```bash
pip install -e .
club init          # interactive wizard: name, collaboration pattern, roles, Master Contract location
club validate      # check the generated config/docs/folders
club mission create # describe a goal in one sentence
club task create    # decompose it into a task under that mission
club agent start developer   # run one agent's poll loop (dummy provider by default)
club status         # see agents, task counts, missions at a glance
club swarm doctor --model qwen3:8b                     # CoA 2.0: needs a local Ollama
club swarm run "Analyze this architecture" --model qwen3:8b
```

Prefer local models: swarm prompts are saved in full inside the run directory, so a cloud-hosted model name
(for example an Ollama `:cloud` model) sends your mission data off the machine.

Full walkthrough: [docs/cli/quickstart.md](docs/cli/quickstart.md).

## Documentation

- [docs/cli/installation.md](docs/cli/installation.md) — requirements, editable install, verifying the `club` command.
- [docs/cli/quickstart.md](docs/cli/quickstart.md) — a full lifecycle, start to finish.
- [docs/cli/commands.md](docs/cli/commands.md) — every command and flag, including `club swarm`.
- [docs/cli/configuration.md](docs/cli/configuration.md) — `club.yaml` reference.
- [docs/cli/patterns.md](docs/cli/patterns.md) — the 5 collaboration patterns and the roles/capabilities each one generates.
- [docs/cli/workflow.md](docs/cli/workflow.md) — the task lifecycle, Git isolation, path policy, PR drafts.
- [docs/cli/providers.md](docs/cli/providers.md) — dummy/shell/Claude/Codex adapters, including the real, unattended-execution safety notes.
- [docs/cli/architecture.md](docs/cli/architecture.md) — module map and contributor guide.
- [docs/02-architecture/SWARM_ENGINE_V2.md](docs/02-architecture/SWARM_ENGINE_V2.md) — CoA 2.0 control plane.
- [docs/04-features/](docs/04-features/) — per-feature notes for recovery, locking, structured output, provider health, and cancellation.
- [ROADMAP_V2.md](ROADMAP_V2.md) — what is implemented and what is planned for CoA 2.x.
- [reports/CoA 2 vantaggio competitivo.md](reports/CoA%202%20vantaggio%20competitivo.md) — sourced competitive positioning (written in Italian).

## Project status

All 10 milestones from the original design brief are implemented: CLI skeleton, init wizard, validation,
status, missions/tasks, the filesystem message bus, the agent runner, the stage-transition workflow engine, Git
worktree isolation, and provider adapters (shell/Claude/Codex). CoA 2.0 adds the bounded text swarm without
removing those workflows, and V2.1 hardens it (recovery, cancellation, locking, budgets, diagnostics). Next on
the roadmap: token accounting, journal integrity, and evaluation/benchmark tooling. Run
`python -m pytest -q` for the current regression suite.

## The dogfooded example project

Before this CLI existed, this same repository was used to prove out its document/task conventions by hand — a
small Node.js health-check HTTP service built via simulated planner/developer/reviewer agents. That history (and
how to run it) is preserved in [docs/dogfood-example.md](docs/dogfood-example.md); it is a real example of the
workflow `club` now automates, not part of the CLI itself.

## License

MIT — see [LICENSE](LICENSE).
