"""Single-process deterministic control plane for the CoA 2.0 vertical slice."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import TypeVar
from contextlib import suppress

from pydantic import BaseModel, ValidationError

from clubs.swarm.dag import PlanValidationError
from clubs.swarm.evaluation import EvaluationEngine
from clubs.swarm.inference import InferenceRouter
from clubs.swarm.locking import RunLock, RunLockedError
from clubs.swarm.manager import SwarmManager
from clubs.swarm.models import (
    CEOPlan, EvaluationRecord, ModelAssessment, RunManifest,
    SwarmPolicy, SwarmRunResult, TaskResult,
)
from clubs.swarm.policy import PolicyEngine
from clubs.swarm.prompts import (
    evaluation_prompt, planning_prompt, repair_prompt, resize_prompt, synthesis_prompt, task_prompt,
)
from clubs.swarm.repository import RunArtifactError, RunRepository
from clubs.swarm.storage import RunStore
from clubs.swarm.structured import StructuredOutputError, parse_structured
from clubs.swarm.scheduler import TaskScheduler


class SwarmError(RuntimeError):
    """The swarm cannot safely continue under its current policy."""


class SwarmCancelled(SwarmError):
    """The run was cancelled cooperatively or by the operator; it remains resumable."""

    def __init__(self, message: str, run_id: str | None = None) -> None:
        super().__init__(message)
        self.run_id = run_id


ModelT = TypeVar("ModelT", bound=BaseModel)


class SwarmEngine:
    def __init__(
        self, root: Path, router: InferenceRouter, *, policy: SwarmPolicy | None = None,
        store_factory=RunStore,
    ) -> None:
        self.root = root.resolve()
        self.router = router
        self.policy = policy or SwarmPolicy()
        self.policy_engine = PolicyEngine(self.policy)
        self.store_factory = store_factory
        self._cancel_event = threading.Event()
        if router.resources.max_concurrent_inferences > self.policy.max_concurrent_inferences:
            raise SwarmError(
                "inference router concurrency exceeds kernel policy: "
                f"{router.resources.max_concurrent_inferences} > {self.policy.max_concurrent_inferences}"
            )
        backend_timeout = getattr(router.backend, "timeout", self.policy.inference_timeout_seconds)
        if backend_timeout > self.policy.inference_timeout_seconds:
            raise SwarmError(
                "inference backend timeout exceeds kernel policy: "
                f"{backend_timeout} > {self.policy.inference_timeout_seconds}"
            )

    def cancel(self) -> None:
        """Request cancellation. Takes effect at the next inference or task boundary; sticky per engine."""
        self._cancel_event.set()

    def _check_cancelled(self, store: RunStore) -> None:
        if self._cancel_event.is_set():
            raise SwarmCancelled("run cancelled by request", store.run_id)

    def _check_budget(self, store: RunStore) -> None:
        limit = self.policy.max_inferences
        if limit is not None and store.inference_count >= limit:
            raise SwarmError(f"inference budget exhausted: {store.inference_count} of {limit} used")
        seconds = self.policy.max_run_seconds
        started = getattr(self, "_started_at", None)
        if seconds is not None and started is not None and time.monotonic() - started >= seconds:
            raise SwarmError(f"run time budget exhausted: {seconds} second(s)")

    def _infer(self, store: RunStore, purpose: str, prompt: str) -> str:
        self._check_cancelled(store)
        self._check_budget(store)
        began = time.monotonic()
        response = self.router.complete(prompt, timeout_seconds=self.policy.inference_timeout_seconds)
        duration = time.monotonic() - began
        if len(response) > self.policy.max_inference_response_chars:
            raise SwarmError(
                f"inference response has {len(response)} characters; "
                f"limit is {self.policy.max_inference_response_chars}"
            )
        store.record_inference(purpose, prompt, response, duration)
        store.emit(
            "inference.completed", purpose=purpose, model=self.router.model,
            duration_seconds=round(duration, 3),
        )
        return response

    def _structured(self, store: RunStore, purpose: str, prompt: str, model_type: type[ModelT]) -> ModelT:
        current_prompt = prompt
        last_error = ""
        for attempt in range(self.policy.max_plan_retries + 1):
            response = self._infer(store, f"{purpose}-attempt-{attempt + 1}", current_prompt)
            try:
                value, method = parse_structured(response, model_type)
                if method != "direct":
                    store.emit("inference.normalized", purpose=purpose, attempt=attempt + 1, method=method)
                return value
            except StructuredOutputError as error:
                last_error = str(error)
                store.emit("inference.invalid", purpose=purpose, attempt=attempt + 1, reason=last_error[:1000])
                if attempt < self.policy.max_plan_retries:
                    current_prompt = repair_prompt(prompt, response, last_error)
        raise SwarmError(f"{purpose} did not return valid structured output: {last_error}")

    def _maybe_shrink(
        self, store: RunStore, planning: str, plan: CEOPlan, recommended: tuple[int, int],
    ) -> CEOPlan:
        """One bounded attempt to shrink a valid plan that exceeds the recommended size.

        The original plan is kept unless the replacement is valid and has strictly fewer tasks; only
        cancellation propagates. Hard limits remain the only reason a plan is refused.
        """
        agents, tasks = recommended
        if len(plan.tasks) <= tasks and len(plan.agents) <= agents:
            return plan
        store.emit(
            "plan.oversized", agents=len(plan.agents), tasks=len(plan.tasks),
            recommended_agents=agents, recommended_tasks=tasks,
        )
        try:
            smaller = self._structured(
                store, "ceo-plan-resize", resize_prompt(planning, plan, agents, tasks), CEOPlan,
            )
            self.policy_engine.validate_plan(smaller)
        except SwarmCancelled:
            raise
        except (SwarmError, PlanValidationError) as error:
            store.emit("plan.resize_rejected", reason=str(error)[:500])
            return plan
        if len(smaller.tasks) >= len(plan.tasks):
            store.emit("plan.resize_rejected", reason="replacement plan is not smaller")
            return plan
        store.emit(
            "plan.resized", tasks_before=len(plan.tasks), tasks_after=len(smaller.tasks),
            agents_before=len(plan.agents), agents_after=len(smaller.agents),
        )
        return smaller

    def run(self, mission: str) -> SwarmRunResult:
        mission = mission.strip()
        if not mission:
            raise SwarmError("mission must not be empty")
        if len(mission) > self.policy.max_mission_chars:
            raise SwarmError(
                f"mission has {len(mission)} characters; limit is {self.policy.max_mission_chars}"
            )

        store = self.store_factory(self.root)
        lock = RunLock(store.path)
        manifest = RunManifest(
            run_id=store.run_id, mission=mission,
            provider=self.router.provider_name, model=self.router.model,
        )
        try:
            lock.acquire()
            self._started_at = time.monotonic()
            store.write_json("manifest.json", manifest)
            store.write_json("policy.json", self.policy)
            store.emit("run.started", mission=mission)
            recommended = self.policy_engine.recommended_plan_size(mission)
            proportional = self.policy.plan_sizing == "proportional"
            planning = planning_prompt(
                mission, min_agents=self.policy.min_agents,
                max_agents=self.policy.max_agents, max_tasks=self.policy.max_tasks,
                recommended_agents=recommended[0] if proportional else None,
                recommended_tasks=recommended[1] if proportional else None,
            )
            plan = self._structured(store, "ceo-plan", planning, CEOPlan)
            self.policy_engine.validate_plan(plan)
            plan = self._maybe_shrink(store, planning, plan, recommended)
            store.write_json("plan.json", plan)
            store.emit("plan.validated", agents=len(plan.agents), tasks=len(plan.tasks))
            return self._execute(store, manifest, plan, create_agents=True)
        except (SwarmCancelled, KeyboardInterrupt) as error:
            self._record_cancellation(store, manifest, error)
            raise self._as_cancelled(store, error) from None
        except Exception as error:
            self._record_failure(store, manifest, error)
            self._raise_swarm_error(error)
        finally:
            lock.release()

    def resume(self, run_id: str) -> SwarmRunResult:
        try:
            run_path = RunRepository(self.root).open(run_id).path
        except RunArtifactError as error:
            raise SwarmError(str(error)) from error
        lock = RunLock(run_path)
        try:
            try:
                lock.acquire()
            except RunLockedError as error:
                raise SwarmError(f"cannot resume {run_id}: {error}") from error
            self._started_at = time.monotonic()
            return self._resume_locked(run_id)
        finally:
            lock.release()

    def _resume_locked(self, run_id: str) -> SwarmRunResult:
        repository = RunRepository(self.root)
        try:
            manifest = repository.load_manifest(run_id)
            if manifest.status == "completed":
                raise SwarmError(f"run {run_id} is already completed")
            persisted_policy = repository.load_policy(run_id)
            if persisted_policy != self.policy:
                raise SwarmError(f"run {run_id} policy does not match the current kernel policy")
            if manifest.provider != self.router.provider_name or manifest.model != self.router.model:
                raise SwarmError(
                    f"run {run_id} requires {manifest.provider}/{manifest.model}, got "
                    f"{self.router.provider_name}/{self.router.model}"
                )
            plan = repository.load_plan(run_id)
            self.policy_engine.validate_plan(plan)
            repository.load_events(run_id)
            resume_plan = repository.plan_resume(run_id, plan, persisted_policy)
            results, evaluations = resume_plan.results, resume_plan.evaluations
            store = repository.open(run_id)
        except (RunArtifactError, PlanValidationError, ValueError) as error:
            raise SwarmError(str(error)) from error

        try:
            store.emit("run.resumed", reused_tasks=len(results), prior_status=manifest.status)
            for task_id, reason in resume_plan.invalidated.items():
                # Audit first: the event is durable before any file moves, so a crash cannot lose it.
                moves = store.prepare_archive(task_id)
                store.emit(
                    "task.invalidated", task_id=task_id, reason=reason,
                    archived=[f"superseded/{destination.name}" for _, destination in moves],
                )
                store.apply_archive(moves)
            manifest = store.update_manifest(manifest, status="running", failure=None)
            return self._execute(
                store, manifest, plan, create_agents=False,
                results_by_task=results, evaluations=evaluations,
            )
        except (SwarmCancelled, KeyboardInterrupt) as error:
            self._record_cancellation(store, manifest, error)
            raise self._as_cancelled(store, error) from None
        except Exception as error:
            self._record_failure(store, manifest, error)
            self._raise_swarm_error(error)

    def _execute(
        self, store: RunStore, manifest: RunManifest, plan: CEOPlan, *, create_agents: bool,
        results_by_task: dict[str, TaskResult] | None = None,
        evaluations: list[EvaluationRecord] | None = None,
    ) -> SwarmRunResult:
        mission = manifest.mission
        manager = SwarmManager(store)
        scheduler = TaskScheduler(plan)
        evaluator = EvaluationEngine(self.policy_engine)
        agents = manager.create_agents(plan, mission) if create_agents else {agent.id: agent for agent in plan.agents}
        manifest = store.update_manifest(manifest, status="running", failure=None)
        results_by_task = dict(results_by_task or {})
        evaluations = list(evaluations or [])

        for task in scheduler.ordered_tasks():
            self._check_cancelled(store)
            if task.id in results_by_task:
                store.emit("task.reused", task_id=task.id, agent_id=task.assigned_agent)
                continue
            agent = agents[task.assigned_agent]
            dependency_results = scheduler.dependency_results(task, results_by_task)
            store.write_json(
                f"tasks/{task.id}/input.json",
                {"task": task.model_dump(mode="json"), "dependency_results": dependency_results},
            )
            manager.remember_task(agent.id, task.id, dependency_results)
            store.emit("task.started", task_id=task.id, agent_id=agent.id)

            assessment: ModelAssessment | None = None
            result: TaskResult | None = None
            evaluation: EvaluationRecord | None = None
            policy_accepted = False
            policy_feedback: list[str] = []
            for iteration in range(1, self.policy.max_task_iterations + 1):
                output = self._infer(
                    store, f"task-{task.id}-iteration-{iteration}",
                    task_prompt(mission, plan.strategy, agent, task, dependency_results, policy_feedback),
                )
                result = TaskResult(
                    task_id=task.id, agent_id=agent.id,
                    iteration=iteration, content=output.strip(),
                )
                store.write_json(f"tasks/{task.id}/result.json", result)
                assessment = self._structured(
                    store, f"evaluation-{task.id}-iteration-{iteration}",
                    evaluation_prompt(mission, task, result, dependency_results), ModelAssessment,
                )
                evaluation, decision = evaluator.record(task.id, result, assessment, len(dependency_results))
                policy_feedback = decision.reasons
                policy_accepted = decision.accepted
                store.write_json(f"tasks/{task.id}/evaluation.json", evaluation)
                store.emit(
                    "task.evaluated", task_id=task.id, iteration=iteration,
                    model_accepted=assessment.accepted, policy_accepted=policy_accepted,
                    score=assessment.score,
                )
                if policy_accepted:
                    break

            if result is None or assessment is None or evaluation is None:
                raise SwarmError(f"task {task.id} produced no result")
            if not policy_accepted:
                raise SwarmError(
                    f"task {task.id} was rejected after {self.policy.max_task_iterations} iteration(s): "
                    f"{'; '.join(policy_feedback) or assessment.rationale}"
                )
            results_by_task[task.id] = result
            evaluations.append(evaluation)
            manager.remember_result(result, assessment)
            store.emit("task.completed", task_id=task.id, agent_id=agent.id)

        manifest = store.update_manifest(manifest, status="synthesizing")
        ordered_results = [results_by_task[task.id] for task in scheduler.ordered_tasks()]
        final_answer = self._infer(
            store, "ceo-synthesis", synthesis_prompt(mission, plan, ordered_results, evaluations),
        ).strip()
        store.write_json(
            "final.json",
            {
                "answer": final_answer,
                "model_generated": True,
                "independently_verified": False,
                "source_task_ids": [result.task_id for result in ordered_results],
            },
        )
        store.write_text(
            "final.md",
            "# CEO synthesis\n\n> Model-generated; not independently verified.\n\n" + final_answer + "\n",
        )
        store.update_manifest(manifest, status="completed", failure=None)
        store.emit("run.completed", tasks=len(ordered_results))
        return SwarmRunResult(
            run_id=store.run_id, final_answer=final_answer,
            run_directory=str(store.path), plan=plan,
            results=ordered_results, evaluations=evaluations,
        )

    @staticmethod
    def _as_cancelled(store: RunStore, error: BaseException) -> SwarmCancelled:
        if isinstance(error, SwarmCancelled):
            return error
        return SwarmCancelled("run interrupted by the operator", store.run_id)

    @staticmethod
    def _record_cancellation(store: RunStore, manifest: RunManifest, error: BaseException) -> None:
        reason = "interrupt" if isinstance(error, KeyboardInterrupt) else "request"
        with suppress(Exception):
            store.update_manifest(manifest, status="cancelled", failure=None)
        with suppress(Exception):
            store.emit("run.cancelled", reason=reason)

    @staticmethod
    def _record_failure(store: RunStore, manifest: RunManifest, error: Exception) -> None:
        with suppress(Exception):
            store.update_manifest(manifest, status="failed", failure=str(error))
        with suppress(Exception):
            store.emit("run.failed", reason=str(error)[:2000])

    @staticmethod
    def _raise_swarm_error(error: Exception) -> None:
        if isinstance(error, SwarmError):
            raise error
        raise SwarmError(str(error)) from error
