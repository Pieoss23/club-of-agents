"""Prompts define LLM decisions; typed models and policy define authority."""

from __future__ import annotations

import json

from clubs.swarm.models import CEOPlan, EvaluationRecord, LogicalAgent, SwarmTask, TaskResult


def planning_prompt(
    mission: str, *, min_agents: int, max_agents: int, max_tasks: int,
    recommended_agents: int | None = None, recommended_tasks: int | None = None,
) -> str:
    sizing = ""
    if recommended_agents is not None and recommended_tasks is not None:
        sizing = (
            f"- Size the plan to the mission: use the fewest agents and tasks that fully answer it. For this mission "
            f"aim for at most {recommended_agents} agents and {recommended_tasks} tasks (the hard limits above still apply).\n"
        )
    return f"""You are the CEO Agent of a text-only analysis swarm.
Create a strategy, temporary specialist roster, and dependency-aware task plan for this mission:

{mission}

Hard constraints enforced by the Python kernel:
- Create between {min_agents} and {max_agents} logical specialist agents.
- Create at most {max_tasks} tasks. Every agent must receive at least one task.
- Task ids must be T1, T2, ...; agent ids must be lowercase-hyphen identifiers.
- Dependencies must reference task ids and form an acyclic graph.
- Tasks can only produce text. No tools, shell commands, codebase edits, network actions, or side effects.
{sizing}- Do NOT create tasks that only summarize, prioritize, rank, report on, or review other tasks: you write the final
  answer yourself after the tasks finish. Merge tasks that cover the same topic; each task needs a distinct,
  substantial deliverable. Add a dependency only when a task truly needs another task's output.
- Write agent roles, task titles, objectives and expected outputs in the same language as the mission
  (ids stay ASCII).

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


def resize_prompt(
    original_prompt: str, plan: CEOPlan, recommended_agents: int, recommended_tasks: int,
) -> str:
    return f"""Your plan is larger than this mission needs: it has {len(plan.agents)} agents and {len(plan.tasks)} tasks,
while the recommended size is at most {recommended_agents} agents and {recommended_tasks} tasks.

Rewrite it smaller: merge tasks that cover the same topic, delete tasks that only summarize, rank, or review other
tasks (you synthesize the final answer yourself), keep dependencies valid, and give every agent at least one task.

Original request:
{original_prompt}

Your current plan:
{plan.model_dump_json(indent=2)}

Return only the JSON object of the smaller plan, in the same shape. No Markdown fences or commentary.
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
    """Ask the CEO to ANSWER the mission, using specialist results as source material.

    The mission leads and trails the prompt (small models follow the beginning and the end best), results are
    plain text sections rather than JSON dumps, and reviewer output is reduced to caveats so the model has
    nothing process-shaped (scores, policy verdicts, hashes) to summarize instead of answering.
    """
    titles = {task.id: task.title for task in plan.tasks}
    sections = "\n\n".join(
        f"### {result.task_id} - {titles.get(result.task_id, 'task')} (by {result.agent_id})\n{result.content}"
        for result in results
    )
    caveats = "\n".join(
        f"- {evaluation.task_id}: {finding}"
        for evaluation in evaluations for finding in evaluation.model_assessment.findings
    ) or "(none)"
    return f"""You are the CEO Agent. Your team of specialists has finished its work. Write the FINAL ANSWER to
the mission below.

MISSION:
{mission}

How to answer:
- Answer the mission directly and completely, in the same language as the mission, in the shape it asks for
  (for example, if it asks for three risks, give exactly three).
- Use the specialist material below as your source. Merge overlaps, drop anything off-topic or repetitive, and
  prefer concrete, specific points over generic ones.
- Do NOT describe the process: no task lists, scores, acceptance verdicts, or summaries of what each
  specialist did. The reader only wants the answer.
- Do not claim to have run tests, tools, or code. State important uncertainty briefly where it matters.
- Plain text or Markdown, not JSON.

Overall strategy used: {plan.strategy}

SPECIALIST MATERIAL:
{sections}

REVIEWER CAVEATS (model judgments, not verified evidence; mention only those that change the answer):
{caveats}

Now write the final answer to the mission: {mission}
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
