"""Kernel policy decisions derived from configuration, never from prompts."""

from __future__ import annotations

from dataclasses import dataclass

from clubs.swarm.dag import validate_plan
from clubs.swarm.models import CEOPlan, ModelAssessment, SwarmPolicy


@dataclass(frozen=True)
class PolicyDecision:
    accepted: bool
    reasons: list[str]


class PolicyEngine:
    def __init__(self, policy: SwarmPolicy) -> None:
        self.policy = policy

    def validate_plan(self, plan: CEOPlan) -> None:
        validate_plan(plan, self.policy)

    def recommended_plan_size(self, mission: str) -> tuple[int, int]:
        """Soft (agents, tasks) target proportional to the mission, clamped to the hard policy limits.

        A crude but deterministic heuristic on mission length. It is only a recommendation: plans up to the hard
        limits stay valid, and at most one shrink attempt is made when a plan exceeds it.
        """
        policy = self.policy
        words = len(mission.split())
        if policy.plan_sizing == "max" or words > 80:
            return policy.max_agents, policy.max_tasks
        agents, tasks = (3, 4) if words <= 25 else (4, 7)
        agents = min(max(agents, policy.min_agents), policy.max_agents)
        tasks = min(max(tasks, agents), policy.max_tasks)
        return agents, tasks

    def evaluate_assessment(self, assessment: ModelAssessment) -> PolicyDecision:
        reasons = list(assessment.findings)
        if not assessment.accepted and not reasons:
            reasons.append(assessment.rationale)
        if assessment.accepted and assessment.score < self.policy.min_acceptance_score:
            reasons.append(
                f"Assessment score {assessment.score:.2f} is below the kernel policy threshold "
                f"{self.policy.min_acceptance_score:.2f}."
            )
        return PolicyDecision(
            accepted=assessment.accepted and assessment.score >= self.policy.min_acceptance_score,
            reasons=reasons,
        )
