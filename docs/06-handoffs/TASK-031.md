# TASK-031 handoff — structured-output recovery

New `clubs.swarm.structured` (extraction + concise errors), `SwarmEngine._structured` now uses it and emits
`inference.normalized`; `repair_prompt` is field-specific and bounded. See
`docs/04-features/FEATURE-031-structured-repair.md`. Verification: `logs/tests/TASK-031.md` (235 + 22 pass).
Independent review not yet run. Stacked on TASK-030 (`2e4070a`); no push/PR/merge.
