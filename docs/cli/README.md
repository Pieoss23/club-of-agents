# `club` CLI documentation

Start here, then jump to the topic you need:

| Guide | For |
|---|---|
| [installation.md](installation.md) | Getting `club` running. |
| [quickstart.md](quickstart.md) | A full lifecycle walkthrough, start to finish. |
| [commands.md](commands.md) | Every command, option, and exit code. |
| [configuration.md](configuration.md) | `.clubs/club.yaml` field-by-field reference. |
| [patterns.md](patterns.md) | The 5 collaboration patterns and what roles/capabilities each generates. |
| [workflow.md](workflow.md) | The task lifecycle, Git worktree isolation, path policy, PR drafts. |
| [providers.md](providers.md) | dummy / shell / Claude / Codex adapters — including safety notes for unattended real providers. |
| [../02-architecture/SWARM_ENGINE_V2.md](../02-architecture/SWARM_ENGINE_V2.md) | The CoA 2.0 swarm: plans, evidence, recovery, cancellation, locking. Commands are in [commands.md](commands.md) under `club swarm`. |
| [architecture.md](architecture.md) | Module map, how a poll tick works, how to add a pattern or provider, testing conventions. |

The first four are user-facing (installing and using `club` day to day). `workflow.md`
and `providers.md` matter once you actually run agents. `architecture.md` is for
anyone changing the CLI's own code.
