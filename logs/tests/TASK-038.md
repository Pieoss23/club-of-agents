# TASK-038 test evidence

- Date: 2026-12-23; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-038-plan-sizing`
- `pytest -o addopts=""`: **289 passed**; `pytest experiments/tests`: **22 passed**
- New `tests/clubs/test_swarm_plan_sizing.py` (12): recommended sizes and clamping, prompt content (with/without
  recommendation), resize prompt, no extra inference within the recommendation, successful shrink (events, plan.json,
  prompt count), rejected shrink for same-size/bigger/garbage replacement, DAG-violating replacement, `max` mode
  (no oversize event and no recommendation in the prompt), KeyboardInterrupt during shrink cancels, shrink counts
  toward the inference budget.
- Mutation checks: removing the "strictly smaller" check failed 2 tests (reverted). A test found that `max` mode
  still printed a recommendation; fixed.
- Live: `RUN-20261223T213522-406a94b0` (qwen3:8b): 3 agents / 3 tasks / 8 inferences / 181 s vs 12 / 30 / 660 s
  for the previous run of the same mission. Shrink path not triggered live.
