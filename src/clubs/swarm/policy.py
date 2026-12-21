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
