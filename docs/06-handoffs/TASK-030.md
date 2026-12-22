# TASK-030 handoff — run lock, latency accounting, budgets

Adds `clubs.swarm.locking.RunLock`, lock use in `SwarmEngine.run/resume`, per-inference latency fields,
and opt-in `max_run_seconds` / `max_inferences` policy budgets. Details: `docs/04-features/FEATURE-030-run-lock-budgets.md`.

Verification: 225 core + 22 experiment tests pass (`logs/tests/TASK-030.md`). Independent review not yet run.
Open: cancellation, token accounting, signed journals. No push/PR/merge. Branch is stacked on TASK-029
(`7d14a92`) in `C:/dev/pi/club-of-agents-v2-1`.
