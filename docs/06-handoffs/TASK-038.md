# TASK-038 handoff — proportional plan sizing

Prompt rules, kernel-computed recommended size, one bounded shrink attempt, `plan_sizing` policy field and
`--plan-size` CLI option. See `docs/04-features/FEATURE-038-plan-sizing.md`; evidence `logs/tests/TASK-038.md`
(289 + 22 pass; one live comparison: 12 tasks/660 s -> 3 tasks/181 s). Open: heuristic uses mission length only;
planner language not reliably followed; shrink path untested live. Stacked on TASK-037 (`a66d332`); no
push/PR/merge. Not independently reviewed.
