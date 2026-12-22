# TASK-032 handoff — provider diagnostics

`clubs.swarm.health`, `club swarm doctor`, and a preflight in `swarm run`/`resume` (`--skip-preflight` to bypass).
See `docs/04-features/FEATURE-032-provider-health.md`; evidence in `logs/tests/TASK-032.md` (244 + 22 pass).
Independent review not yet run. Stacked on TASK-031 (`1cce8cb`); no push/PR/merge. Not verified against a live
Ollama (none running on this machine); behavior against a real `/v1/models` is covered by fixtures only.
