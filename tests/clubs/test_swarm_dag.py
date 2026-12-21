from __future__ import annotations

import pytest

from clubs.swarm.dag import PlanValidationError, topological_order, validate_plan
from clubs.swarm.models import CEOPlan, LogicalAgent, SwarmPolicy, SwarmTask


def _plan(*, dependencies: list[str] | None = None) -> CEOPlan:
    return CEOPlan(
        strategy="Split analysis and synthesis across bounded specialists.",
        agents=[
            LogicalAgent(id="analyst", role="Architecture analyst", objective="Analyze the supplied architecture carefully."),
            LogicalAgent(id="critic", role="Critical reviewer", objective="Review evidence and identify material gaps."),
        ],
        tasks=[
            SwarmTask(
                id="T1", title="Analyze architecture", objective="Identify the principal architectural strengths and risks.",
                assigned_agent="analyst", dependencies=dependencies or [], expected_output="A structured architecture assessment.",
            ),
            SwarmTask(
                id="T2", title="Review assessment", objective="Critically review the assessment and refine its conclusions.",
                assigned_agent="critic", dependencies=["T1"], expected_output="A refined evidence-aware review.",
            ),
        ],
    )


def test_valid_plan_has_stable_topological_order() -> None:
    plan = _plan()
    validate_plan(plan, SwarmPolicy())
    assert [task.id for task in topological_order(plan.tasks)] == ["T1", "T2"]


def test_cycle_is_rejected_by_kernel() -> None:
    plan = _plan(dependencies=["T2"])
    with pytest.raises(PlanValidationError, match="cycle"):
        validate_plan(plan, SwarmPolicy())


def test_unknown_agent_is_rejected_by_kernel() -> None:
    plan = _plan()
    plan.tasks[0].assigned_agent = "invented-agent"
    with pytest.raises(PlanValidationError, match="unknown agents"):
        validate_plan(plan, SwarmPolicy())


def test_every_created_agent_must_receive_work() -> None:
    plan = _plan()
    plan.tasks[1].assigned_agent = "analyst"
    with pytest.raises(PlanValidationError, match="without assigned tasks"):
        validate_plan(plan, SwarmPolicy())


def test_policy_rejects_inverted_agent_range() -> None:
    with pytest.raises(ValueError, match="min_agents must not exceed max_agents"):
        SwarmPolicy(min_agents=5, max_agents=2)
