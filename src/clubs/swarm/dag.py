"""Deterministic validation and ordering for CEO-proposed task graphs."""

from __future__ import annotations

from collections import Counter

from clubs.swarm.models import CEOPlan, SwarmPolicy, SwarmTask


class PlanValidationError(ValueError):
    """The proposed plan violates a kernel-enforced invariant."""


def validate_plan(plan: CEOPlan, policy: SwarmPolicy) -> None:
    if not policy.min_agents <= len(plan.agents) <= policy.max_agents:
        raise PlanValidationError(
            f"plan has {len(plan.agents)} agents; policy requires "
            f"{policy.min_agents}..{policy.max_agents}"
        )
    if len(plan.tasks) > policy.max_tasks:
        raise PlanValidationError(f"plan has {len(plan.tasks)} tasks; limit is {policy.max_tasks}")

    agent_ids = [agent.id for agent in plan.agents]
    if len(set(agent_ids)) != len(agent_ids):
        raise PlanValidationError("agent ids must be unique")
    task_ids = [task.id for task in plan.tasks]
    if len(set(task_ids)) != len(task_ids):
        raise PlanValidationError("task ids must be unique")

    known_agents = set(agent_ids)
    known_tasks = set(task_ids)
    assignment_counts = Counter(task.assigned_agent for task in plan.tasks)
    unknown_agents = sorted(set(assignment_counts) - known_agents)
    if unknown_agents:
        raise PlanValidationError(f"tasks reference unknown agents: {', '.join(unknown_agents)}")
    unused_agents = sorted(known_agents - set(assignment_counts))
    if unused_agents:
        raise PlanValidationError(f"agents without assigned tasks: {', '.join(unused_agents)}")
    overloaded = sorted(
        agent_id for agent_id, count in assignment_counts.items()
        if count > policy.max_tasks_per_agent
    )
    if overloaded:
        raise PlanValidationError(
            f"agents exceed max_tasks_per_agent={policy.max_tasks_per_agent}: {', '.join(overloaded)}"
        )

    for task in plan.tasks:
        if task.id in task.dependencies:
            raise PlanValidationError(f"task {task.id} depends on itself")
        unknown = sorted(set(task.dependencies) - known_tasks)
        if unknown:
            raise PlanValidationError(f"task {task.id} has unknown dependencies: {', '.join(unknown)}")
        if len(set(task.dependencies)) != len(task.dependencies):
            raise PlanValidationError(f"task {task.id} repeats a dependency")

    topological_order(plan.tasks)


def topological_order(tasks: list[SwarmTask]) -> list[SwarmTask]:
    """Return a stable topological order or reject a cyclic graph."""
    by_id = {task.id: task for task in tasks}
    indegree = {task.id: len(task.dependencies) for task in tasks}
    dependants: dict[str, list[str]] = {task.id: [] for task in tasks}
    for task in tasks:
        for dependency in task.dependencies:
            if dependency not in dependants:
                raise PlanValidationError(f"task {task.id} has unknown dependency: {dependency}")
            dependants[dependency].append(task.id)

    ready = sorted(task_id for task_id, degree in indegree.items() if degree == 0)
    ordered: list[SwarmTask] = []
    while ready:
        task_id = ready.pop(0)
        ordered.append(by_id[task_id])
        for dependant in sorted(dependants[task_id]):
            indegree[dependant] -= 1
            if indegree[dependant] == 0:
                ready.append(dependant)
                ready.sort()
    if len(ordered) != len(tasks):
        cyclic = sorted(task_id for task_id, degree in indegree.items() if degree > 0)
        raise PlanValidationError(f"task dependency graph contains a cycle involving: {', '.join(cyclic)}")
    return ordered
