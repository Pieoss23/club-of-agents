"""Creation and memory management for run-scoped logical agents."""

from __future__ import annotations

from clubs.swarm.models import CEOPlan, LogicalAgent, ModelAssessment, TaskResult
from clubs.swarm.storage import RunStore


class SwarmManager:
    def __init__(self, store: RunStore) -> None:
        self.store = store

    def create_agents(self, plan: CEOPlan, mission: str) -> dict[str, LogicalAgent]:
        agents = {agent.id: agent for agent in plan.agents}
        for agent in plan.agents:
            self.store.write_json(f"agents/{agent.id}/profile.json", agent)
            self.store.append_jsonl(
                f"agents/{agent.id}/memory.jsonl",
                {"type": "agent.created", "mission": mission, "role": agent.role},
            )
            self.store.emit("agent.created", agent_id=agent.id, role=agent.role)
        return agents

    def remember_task(self, agent_id: str, task_id: str, dependency_results: dict[str, str]) -> None:
        self.store.append_jsonl(
            f"agents/{agent_id}/memory.jsonl",
            {"type": "task.received", "task_id": task_id, "dependency_results": dependency_results},
        )

    def remember_result(self, result: TaskResult, assessment: ModelAssessment) -> None:
        self.store.append_jsonl(
            f"agents/{result.agent_id}/memory.jsonl",
            {
                "type": "task.completed", "task_id": result.task_id, "result": result.content,
                "model_assessment": assessment.model_dump(mode="json"),
            },
        )
