# FEATURE-038 — proportional CEO plans

## Problem (observed live)

For the mission "Elenca 3 rischi di un'architettura a plugin", `qwen3:8b` produced 3 agents and **12 tasks**:
three real topics (scalability, security, maintainability), seven follow-up tasks re-splitting the same topics
(dependency conflicts, security protocols, update process, ...), and two pure summary tasks (T11 "Risk
Prioritization", T12 "Recommendation Summary") that duplicate what the CEO synthesis does anyway. The run cost
30 inferences (660 s of model time, ~11 minutes wall clock including a resume).

## Change

1. `planning_prompt` rules: size the plan to the mission; never create tasks that only summarize, prioritize,
   rank, report on or review other tasks; merge tasks on the same topic; add dependencies only when needed;
   write roles/titles/objectives in the mission's language.
2. `PolicyEngine.recommended_plan_size(mission)`: deterministic soft target from mission word count
   (<= 25 words: 3 agents / 4 tasks; <= 80: 4 / 7; longer or `plan_sizing="max"`: the hard limits), clamped to the policy.
3. `SwarmEngine._maybe_shrink`: if a *valid* plan exceeds the target, one extra inference (`ceo-plan-resize`)
   asks for a smaller plan. The original plan is kept if the replacement fails to parse, violates the DAG or
   limits, or is not strictly smaller. Only cancellation propagates. Events: `plan.oversized`, then
   `plan.resized` or `plan.resize_rejected`. The extra inference counts toward `max_inferences`.
4. Policy field `plan_sizing: "proportional" | "max"` (default proportional), CLI `--plan-size`. Persisted
   policies without the field read as the default, so older runs still resume.

Hard limits are unchanged and remain the only reason a plan is refused.

## Evidence (same mission, same model, one run each)

| | before | after |
|---|---|---|
| agents / tasks | 3 / 12 | 3 / 3 (security, performance, compatibility) |
| inferences | 30 | 8 |
| model time | 660 s | 181 s |
| final answer | (old synthesis prompt: summary of assessments) | exactly 3 risks, in Italian, 514 chars |

The "after" run included the TASK-037 synthesis prompt, so the answer quality gain is shared between the two
changes. In this run the plan was already within the recommendation, so the shrink path (item 3) did **not** fire:
it is verified only with fake backends. Single sample, not a benchmark.

## Known limits

- The target depends only on mission length: a short but broad mission is recommended too small. It is a
  suggestion; use `--plan-size max` (and `--max-tasks`) for broad missions.
- The plan itself was written in English although the mission was Italian: the language instruction is followed
  by the synthesis step but not reliably by the planner/specialists on an 8B model.
- A shrink attempt costs one planning-sized inference even when it is rejected.
- Pre-existing: an oversized plan within hard limits is accepted; only over-limit plans fail the run.

## Rollback

Remove `_maybe_shrink`, `resize_prompt`, `recommended_plan_size`, the `plan_sizing` field and the CLI option;
restore the previous `planning_prompt`.
