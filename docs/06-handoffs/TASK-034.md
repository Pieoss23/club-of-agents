# TASK-034 handoff — review fixes

Fixes from the independent review of TASK-029..033: resume re-executes missing/stale/rejected tasks (evidence
archived), race-free lock recovery, plus minor hardening. See `docs/04-features/FEATURE-034-resume-rerun-lock-hardening.md`
and `logs/tests/TASK-034.md` (264 + 22 pass). Behavior change: states previously rejected as "ambiguous" now re-run.
Second independent review of this change not yet done. Stacked on TASK-033 (`09ce1bc`); no push/PR/merge.
