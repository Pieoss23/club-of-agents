"""Typed contracts crossing the CoA 2.0 control-plane boundary."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SwarmPolicy(StrictModel):
    min_agents: int = Field(default=2, ge=2, le=5)
    max_agents: int = Field(default=5, ge=2, le=5)
    max_tasks: int = Field(default=12, ge=1, le=100)
    max_tasks_per_agent: int = Field(default=6, ge=1, le=50)
    max_plan_retries: int = Field(default=1, ge=0, le=3)
    max_task_iterations: int = Field(default=2, ge=1, le=5)
    min_acceptance_score: float = Field(default=0.7, ge=0.0, le=1.0)
    inference_timeout_seconds: int = Field(default=600, ge=1, le=3600)
    max_concurrent_inferences: int = Field(default=1, ge=1, le=16)
    max_mission_chars: int = Field(default=20_000, ge=100, le=1_000_000)
    max_inference_response_chars: int = Field(default=100_000, ge=1000, le=10_000_000)
    plan_sizing: Literal["proportional", "max"] = "proportional"
    max_run_seconds: int | None = Field(default=None, ge=1, le=604_800)
    max_inferences: int | None = Field(default=None, ge=1, le=100_000)

    @model_validator(mode="after")
    def validate_agent_range(self) -> "SwarmPolicy":
        if self.min_agents > self.max_agents:
            raise ValueError("min_agents must not exceed max_agents")
        return self


class LogicalAgent(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    role: str = Field(min_length=3, max_length=80)
    objective: str = Field(min_length=10, max_length=500)


class SwarmTask(StrictModel):
    id: str = Field(pattern=r"^T[0-9]{1,3}$")
    title: str = Field(min_length=3, max_length=120)
    objective: str = Field(min_length=10, max_length=1000)
    assigned_agent: str
    dependencies: list[str] = Field(default_factory=list)
    expected_output: str = Field(min_length=5, max_length=500)


class CEOPlan(StrictModel):
    strategy: str = Field(min_length=10, max_length=2000)
    agents: list[LogicalAgent] = Field(min_length=2, max_length=5)
    tasks: list[SwarmTask] = Field(min_length=1)


class KernelEvidence(StrictModel):
    kind: Literal["schema_validation", "dependency_delivery", "inference_completion", "artifact_persistence"]
    description: str
    observed_at: str = Field(default_factory=now_iso)


class ModelAssessment(StrictModel):
    accepted: bool
    score: float = Field(ge=0.0, le=1.0)
    findings: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=1)


class TaskResult(StrictModel):
    task_id: str
    agent_id: str
    iteration: int = Field(ge=1)
    content: str = Field(min_length=1)
    completed_at: str = Field(default_factory=now_iso)


class EvaluationRecord(StrictModel):
    task_id: str
    model_assessment: ModelAssessment
    policy_accepted: bool
    policy_reasons: list[str] = Field(default_factory=list)
    result_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    kernel_evidence: list[KernelEvidence]
    test_evidence: list[str] = Field(default_factory=list)


RunStatus = Literal["planning", "running", "synthesizing", "completed", "failed", "cancelled"]


class RunManifest(StrictModel):
    schema_version: Literal[1] = 1
    run_id: str
    mission: str
    provider: str
    model: str
    status: RunStatus = "planning"
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)
    failure: str | None = None


class SwarmRunResult(StrictModel):
    run_id: str
    final_answer: str = Field(min_length=1)
    run_directory: str
    plan: CEOPlan
    results: list[TaskResult]
    evaluations: list[EvaluationRecord]


class RunSummary(StrictModel):
    run_id: str
    status: str
    model: str
    mission: str
    updated_at: str
    error: str | None = None


def task_result_sha256(result: TaskResult) -> str:
    canonical = json.dumps(
        result.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
