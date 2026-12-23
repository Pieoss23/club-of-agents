"""Validated read model for persisted swarm runs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from clubs.swarm.dag import topological_order
from clubs.swarm.models import (
    CEOPlan, EvaluationRecord, RunManifest, RunSummary, SwarmPolicy, TaskResult, task_result_sha256,
)
from clubs.swarm.policy import PolicyEngine
from clubs.swarm.storage import RunStore


@dataclass
class ResumePlan:
    results: dict[str, TaskResult]
    evaluations: list[EvaluationRecord]
    invalidated: dict[str, str]  # task id -> reason its persisted artifacts are superseded


class RunArtifactError(ValueError):
    """A persisted run is missing, corrupt, or internally inconsistent."""


class RunRepository:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.runs_root = self.root / ".clubs" / "swarm" / "runs"

    def open(self, run_id: str) -> RunStore:
        try:
            return RunStore.open(self.root, run_id)
        except (FileNotFoundError, ValueError) as error:
            raise RunArtifactError(str(error)) from error

    def load_manifest(self, run_id: str) -> RunManifest:
        store = self.open(run_id)
        try:
            manifest = RunManifest.model_validate(store.read_json("manifest.json"))
        except (FileNotFoundError, ValueError, ValidationError) as error:
            raise RunArtifactError(f"invalid manifest for run {run_id}: {error}") from error
        if manifest.run_id != run_id:
            raise RunArtifactError(
                f"manifest run id {manifest.run_id!r} does not match directory {run_id!r}"
            )
        return manifest

    def load_policy(self, run_id: str) -> SwarmPolicy:
        store = self.open(run_id)
        try:
            return SwarmPolicy.model_validate(store.read_json("policy.json"))
        except (FileNotFoundError, ValueError, ValidationError) as error:
            raise RunArtifactError(f"invalid policy for run {run_id}: {error}") from error

    def load_plan(self, run_id: str) -> CEOPlan:
        store = self.open(run_id)
        try:
            return CEOPlan.model_validate(store.read_json("plan.json"))
        except (FileNotFoundError, ValueError, ValidationError) as error:
            raise RunArtifactError(f"run {run_id} has no valid resumable plan: {error}") from error

    def load_events(self, run_id: str) -> list[dict]:
        store = self.open(run_id)
        events = store.read_jsonl("events.jsonl")
        previous = 0
        for event in events:
            schema_version = event.get("schema_version", 1)
            if schema_version != 1:
                raise RunArtifactError(
                    f"run {run_id} uses unsupported event schema version {schema_version!r}"
                )
            sequence = event.get("sequence")
            if not isinstance(sequence, int) or sequence != previous + 1:
                raise RunArtifactError(
                    f"run {run_id} has invalid event sequence: expected {previous + 1}, got {sequence!r}"
                )
            if event.get("run_id") != run_id:
                raise RunArtifactError(f"run {run_id} contains an event for another run")
            previous = sequence
        return events

    def list_runs(self) -> list[RunSummary]:
        try:
            runs_root = RunStore.validated_runs_root(self.root)
        except ValueError as error:
            raise RunArtifactError(str(error)) from error
        if not runs_root.is_dir():
            return []
        summaries = []
        for path in sorted(runs_root.iterdir(), key=lambda item: item.name, reverse=True):
            if not path.is_dir():
                continue
            try:
                manifest = self.load_manifest(path.name)
            except RunArtifactError as error:
                summaries.append(RunSummary(
                    run_id=path.name, status="corrupt", model="-", mission="-", updated_at="-", error=str(error),
                ))
            else:
                summaries.append(RunSummary(
                    run_id=manifest.run_id, status=manifest.status, model=manifest.model,
                    mission=manifest.mission, updated_at=manifest.updated_at,
                ))
        return summaries

    def plan_resume(self, run_id: str, plan: CEOPlan, policy: SwarmPolicy) -> ResumePlan:
        """Split the plan into a reusable accepted prefix and tasks that must be re-executed.

        A task is reusable only if its result and evaluation both exist, the evaluation's digest matches the
        result, and the kernel policy accepts it. A task whose pair is incomplete, stale (digest mismatch) or
        rejected is re-executed, together with every later task in topological order (their dependency
        results may change). Corruption signals are never re-executed silently: unreadable artifacts,
        mismatching identifiers, forged policy decisions, incomplete kernel evidence and legacy evaluations
        without a digest raise RunArtifactError.
        """
        store = self.open(run_id)
        results: dict[str, TaskResult] = {}
        evaluations: list[EvaluationRecord] = []
        invalidated: dict[str, str] = {}
        policy_engine = PolicyEngine(policy)
        first_pending: str | None = None
        for task in topological_order(plan.tasks):
            if first_pending is not None:
                if any((store.path / "tasks" / task.id / name).is_file() for name in ("result.json", "evaluation.json")):
                    invalidated[task.id] = f"upstream task {first_pending} must be re-executed"
                continue
            result_path = store.path / "tasks" / task.id / "result.json"
            evaluation_path = store.path / "tasks" / task.id / "evaluation.json"
            has_result, has_evaluation = result_path.is_file(), evaluation_path.is_file()
            reason = self._pending_reason(has_result, has_evaluation)
            if reason is None:
                reason = self._reuse_or_reason(
                    run_id, store, task, policy_engine, results, evaluations,
                )
            if reason is not None:
                first_pending = task.id
                if has_result or has_evaluation:
                    invalidated[task.id] = reason
        return ResumePlan(results=results, evaluations=evaluations, invalidated=invalidated)

    @staticmethod
    def _pending_reason(has_result: bool, has_evaluation: bool) -> str | None:
        if not has_result and not has_evaluation:
            return "not started"
        if has_result and not has_evaluation:
            return "result without evaluation (interrupted before evaluation was persisted)"
        if has_evaluation and not has_result:
            return "evaluation without result"
        return None

    def _reuse_or_reason(
        self, run_id: str, store: RunStore, task, policy_engine: PolicyEngine,
        results: dict[str, TaskResult], evaluations: list[EvaluationRecord],
    ) -> str | None:
        """Append the task to the reusable prefix and return None, or return why it must re-run."""
        try:
            result = TaskResult.model_validate(store.read_json(f"tasks/{task.id}/result.json"))
            evaluation = EvaluationRecord.model_validate(store.read_json(f"tasks/{task.id}/evaluation.json"))
        except (ValueError, ValidationError) as error:
            raise RunArtifactError(f"run {run_id} task {task.id} has invalid persisted state: {error}") from error
        if result.task_id != task.id or result.agent_id != task.assigned_agent or evaluation.task_id != task.id:
            raise RunArtifactError(f"run {run_id} task {task.id} persisted identifiers do not match the plan")
        if evaluation.result_sha256 is None:
            raise RunArtifactError(
                f"run {run_id} task {task.id} has no result digest and cannot be safely reused"
            )
        decision = policy_engine.evaluate_assessment(evaluation.model_assessment)
        if evaluation.policy_accepted != decision.accepted or evaluation.policy_reasons != decision.reasons:
            raise RunArtifactError(
                f"run {run_id} task {task.id} persisted policy decision does not match kernel policy"
            )
        required_evidence = {
            "schema_validation", "dependency_delivery", "inference_completion", "artifact_persistence",
        }
        if {evidence.kind for evidence in evaluation.kernel_evidence} != required_evidence:
            raise RunArtifactError(
                f"run {run_id} task {task.id} does not contain the required kernel evidence set"
            )
        if task_result_sha256(result) != evaluation.result_sha256:
            return "stale or modified result: digest does not match its evaluation"
        if not decision.accepted:
            return "evaluation was rejected by kernel policy"
        results[task.id] = result
        evaluations.append(evaluation)
        return None
