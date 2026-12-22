"""Prompts define LLM decisions; typed models and policy define authority."""

from __future__ import annotations

import json

from clubs.swarm.models import CEOPlan, EvaluationRecord, LogicalAgent, SwarmTask, TaskResult


def planning_prompt(mission: str, *, min_agents: int, max_agents: int, max_tasks: int) -> str:
    return f"""You are the CEO Agent of a text-only analysis swarm.
Create a strategy, temporary specialist roster, and dependency-aware task plan for this mission:

{mission}

Hard constraints enforced by the Python kernel:
- Create between {min_agents} and {max_agents} logical specialist agents.
- Create at most {max_tasks} tasks. Every agent must receive at least one task.
- Task ids must be T1, T2, ...; agent ids must be lowercase-hyphen identifiers.
- Dependencies must reference task ids and form an acyclic graph.
- Tasks can only produce text. No tools, shell commands, codebase edits, network actions, or side effects.

Return only one JSON object with exactly this shape:
{{
  "strategy": "overall approach",
  "agents": [
    {{"id": "specialist-id", "role": "role name", "objective": "bounded responsibility"}}
  ],
  "tasks": [
    {{
      "id": "T1",
      "title": "short title",
      "objective": "specific textual analysis task",
      "assigned_agent": "specialist-id",
      "dependencies": [],
      "expected_output": "what the agent must return"
    }}
  ]
}}
"""


def task_prompt(
    mission: str, strategy: str, agent: LogicalAgent, task: SwarmTask,
    dependency_results: dict[str, str], feedback: list[str] | None = None,
) -> str:
    dependencies = json.dumps(dependency_results, indent=2, ensure_ascii=False) if dependency_results else "{}"
    feedback_block = "\n".join(f"- {item}" for item in (feedback or [])) or "(none)"
    return f"""You are logical agent '{agent.id}', acting as {agent.role}.
Your bounded objective: {agent.objective}

Mission: {mission}
CEO strategy: {strategy}

Task {task.id}: {task.title}
Task objective: {task.objective}
Expected output: {task.expected_output}

Direct dependency results supplied by the kernel:
{dependencies}

Evaluation feedback from a prior iteration:
{feedback_block}

Return the requested textual result. Do not claim to have run tests, tools, shell commands,
network requests, or code changes. You have no tools and cannot create side effects.
"""


def evaluation_prompt(
    mission: str, task: SwarmTask, result: TaskResult, dependency_results: dict[str, str],
) -> str:
    return f"""You are the CEO's result reviewer. Assess whether the textual result satisfies
the task objective and expected output. This is a MODEL JUDGMENT, not test evidence.

Mission and available source context:
{mission}

Direct dependency results:
{json.dumps(dependency_results, indent=2, ensure_ascii=False)}

Task: {task.model_dump_json(indent=2)}
Candidate result:
{result.content}

Return only JSON:
{{
  "accepted": true,
  "score": 0.85,
  "findings": [],
  "rationale": "concise explanation"
}}
Use accepted=false and actionable findings when revision is needed. Reject material factual claims
that are unsupported by the mission or dependency context; when context is insufficient, the result
must clearly label assumptions and uncertainty instead of inventing architecture details. The score
must be consistent with the verdict: accepted results should normally score at least 0.70.
"""


def synthesis_prompt(
    mission: str, plan: CEOPlan, results: list[TaskResult], evaluations: list[EvaluationRecord],
) -> str:
    payload = {
        "mission": mission,
        "strategy": plan.strategy,
        "results": [result.model_dump(mode="json") for result in results],
        "evaluations": [evaluation.model_dump(mode="json") for evaluation in evaluations],
    }
    return f"""You are the CEO Agent. Produce the final answer to the mission using the accepted
specialist results below. Reconcile overlaps, state important uncertainty, and never describe a
model assessment as test evidence. Return a clear standalone answer, not JSON.

{json.dumps(payload, indent=2, ensure_ascii=False)}
"""


def repair_prompt(original_prompt: str, invalid_response: str, error: str) -> str:
    from clubs.swarm.structured import MAX_ERROR_CHARS, MAX_REPAIR_RESPONSE_CHARS, strip_reasoning

    visible = strip_reasoning(invalid_response)
    if len(visible) > MAX_REPAIR_RESPONSE_CHARS:
        visible = visible[:MAX_REPAIR_RESPONSE_CHARS] + "\n...(truncated)"
    return f"""The previous response failed strict JSON schema validation.
Fix exactly these problems:
{error[:MAX_ERROR_CHARS]}

Original request:
{original_prompt}

Invalid response (possibly truncated):
{visible}

Return only one corrected JSON object with exactly the requested keys. No Markdown fences,
no commentary, no reasoning text.
"""
