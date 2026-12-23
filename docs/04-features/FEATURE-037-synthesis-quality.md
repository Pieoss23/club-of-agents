# FEATURE-037 — final synthesis answers the mission

## Problem (observed in a live run)

Run `RUN-20261223T211117-3e16f965` (`qwen3:8b`, mission "Elenca 3 rischi di un'architettura a plugin", 12 tasks)
completed correctly but its final answer was "Summary of Task Assessments and Findings": it summarized scores and
acceptance verdicts of nine tasks (the plan had twelve) instead of listing three risks. The synthesis prompt was
36,776 characters, mostly a JSON dump of every `TaskResult` and `EvaluationRecord` (kernel evidence, hashes,
scores), with the mission only as a JSON key and one line of instruction.

## Change (`clubs.swarm.prompts.synthesis_prompt`)

- Mission is stated at the top and repeated in the final line.
- Explicit rules: answer directly, in the mission's language and shape, merge overlaps, do not narrate the
  process (tasks, scores, verdicts), do not claim tests or tools, brief uncertainty only where it matters.
- Specialist output is plain `### T1 - <title> (by <agent>)` sections in plan order, not JSON.
- Reviewer output is reduced to its `findings`, labelled "model judgments, not verified evidence"; scores,
  verdicts, hashes and kernel evidence are no longer shown to the model.

The kernel still persists full evaluations and still labels the synthesis `independently_verified: false`.

## Evidence (same inputs, same model)

| | old prompt | new prompt |
|---|---|---|
| prompt size | 36,776 chars | 16,603 chars |
| answer | summary of task assessments | exactly 3 risks, directly answering |
| time | minutes of a 30-inference run | 18 s for the synthesis call |

One A/B call per prompt on `qwen3:8b` using the saved run's results (script not committed). This is a single
sample, not a benchmark.

## Known limits

- The new answer mixed Italian, English and Portuguese: the specialists' own results were already mixed, and
  the 8B model follows "same language as the mission" imperfectly. Not fixed here.
- The CEO still over-plans (12 tasks for a three-line mission); `--max-tasks`/`--max-agents` are the workaround.
- Very large result sets can still exceed the model's context; there is no context budgeting yet.
- Final answers are not verified against the specialist material.

## Rollback

Restore the previous `synthesis_prompt` body.
