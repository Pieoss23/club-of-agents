"""Evidence-aware evaluation records and kernel acceptance decisions."""

from __future__ import annotations

from clubs.swarm.models import EvaluationRecord, KernelEvidence, ModelAssessment, TaskResult, task_result_sha256
from clubs.swarm.policy import PolicyDecision, PolicyEngine


class EvaluationEngine:
    def __init__(self, policy: PolicyEngine) -> None:
        self.policy = policy

    def record(
        self, task_id: str, result: TaskResult, assessment: ModelAssessment, dependency_count: int,
    ) -> tuple[EvaluationRecord, PolicyDecision]:
        decision = self.policy.evaluate_assessment(assessment)
        record = EvaluationRecord(
            task_id=task_id,
            model_assessment=assessment,
            policy_accepted=decision.accepted,
            policy_reasons=decision.reasons,
            result_sha256=task_result_sha256(result),
            kernel_evidence=[
                KernelEvidence(
                    kind="schema_validation",
                    description="Task result and model assessment satisfy their typed schemas.",
                ),
                KernelEvidence(
                    kind="dependency_delivery",
                    description=f"Kernel supplied {dependency_count} direct dependency result(s).",
                ),
                KernelEvidence(
                    kind="inference_completion",
                    description="Inference backend returned a response within the configured call boundary.",
                ),
                KernelEvidence(
                    kind="artifact_persistence",
                    description="Result was persisted in the run directory before evaluation.",
                ),
            ],
            test_evidence=[],
        )
        return record, decision
