"""Readiness and dependency context for the validated task DAG."""

from __future__ import annotations

from clubs.swarm.dag import topological_order
from clubs.swarm.models import CEOPlan, SwarmTask, TaskResult


class TaskScheduler:
    def __init__(self, plan: CEOPlan) -> None:
        self._ordered = topological_order(plan.tasks)

    def ordered_tasks(self) -> list[SwarmTask]:
        return list(self._ordered)

    @staticmethod
    def dependency_results(task: SwarmTask, completed: dict[str, TaskResult]) -> dict[str, str]:
        return {dependency: completed[dependency].content for dependency in task.dependencies}
