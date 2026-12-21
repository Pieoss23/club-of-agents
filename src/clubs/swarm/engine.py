"""Single-process deterministic control plane for the CoA 2.0 vertical slice."""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar
from contextlib import suppress

from pydantic import BaseModel, ValidationError

from clubs.adapters.prompts import parse_json_response
from clubs.swarm.dag import PlanValidationError
from clubs.swarm.evaluation import EvaluationEngine
from clubs.swarm.inference import InferenceRouter
from clubs.swarm.manager import SwarmManager
from clubs.swarm.models import (
    CEOPlan, EvaluationRecord, ModelAssessment, RunManifest,
    SwarmPolicy, SwarmRunResult, TaskResult,
)
from clubs.swarm.policy import PolicyEngine
from clubs.swarm.prompts import evaluation_prompt, planning_prompt, repair_prompt, synthesis_prompt, task_prompt
from clubs.swarm.storage import RunStore
from clubs.swarm.scheduler import TaskScheduler


class SwarmError(RuntimeError):
    """The swarm cannot safely continue under its current policy."""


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

    def _infer(self, store: RunStore, purpose: str, prompt: str) -> str:
        response = self.router.complete(prompt, timeout_seconds=self.policy.inference_timeout_seconds)
        if len(response) > self.policy.max_inference_response_chars:
            raise SwarmError(
                f"inference response has {len(response)} characters; "
                f"limit is {self.policy.max_inference_response_chars}"
            )
        store.record_inference(purpose, prompt, response)
        store.emit("inference.completed", purpose=purpose, model=self.router.model)
        return response

    def _structured(self, store: RunStore, purpose: str, prompt: str, model_type: type[ModelT]) -> ModelT:
        current_prompt = prompt
        last_error = ""
        for attempt in range(self.policy.max_plan_retries + 1):
            response = self._infer(store, f"{purpose}-attempt-{attempt + 1}", current_prompt)
            try:
                return model_type.model_validate(parse_json_response(response))
            except (ValueError, ValidationError) as error:
                last_error = str(error)
                store.emit("inference.invalid", purpose=purpose, attempt=attempt + 1, reason=last_error[:1000])
                if attempt < self.policy.max_plan_retries:
                    current_prompt = repair_prompt(prompt, response, last_error)
        raise SwarmError(f"{purpose} did not return valid structured output: {last_error}")

    def run(self, mission: str) -> SwarmRunResult:
        mission = mission.strip()
        if not mission:
            raise SwarmError("mission must not be empty")
        if len(mission) > self.policy.max_mission_chars:
            raise SwarmError(
                f"mission has {len(mission)} characters; limit is {self.policy.max_mission_chars}"
            )

        store = self.store_factory(self.root)
        manifest = RunManifest(
            run_id=store.run_id, mission=mission,
            provider=self.router.provider_name, model=self.router.model,
        )
        try:
            store.write_json("manifest.json", manifest)
            store.write_json("policy.json", self.policy)
            store.emit("run.started", mission=mission)
            plan = self._structured(
                store, "ceo-plan",
                planning_prompt(
                    mission, min_agents=self.policy.min_agents,
                    max_agents=self.policy.max_agents, max_tasks=self.policy.max_tasks,
                ),
                CEOPlan,
            )
            self.policy_engine.validate_plan(plan)
            store.write_json("plan.json", plan)
            store.emit("plan.validated", agents=len(plan.agents), tasks=len(plan.tasks))

            manager = SwarmManager(store)
            scheduler = TaskScheduler(plan)
            evaluator = EvaluationEngine(self.policy_engine)
            agents = manager.create_agents(plan, mission)

            manifest = store.update_manifest(manifest, status="running")
            results_by_task: dict[str, TaskResult] = {}
            evaluations: list[EvaluationRecord] = []

            for task in scheduler.ordered_tasks():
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
                    evaluation, decision = evaluator.record(task.id, assessment, len(dependency_results))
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
            manifest = store.update_manifest(manifest, status="completed")
            store.emit("run.completed", tasks=len(ordered_results))
            return SwarmRunResult(
                run_id=store.run_id, final_answer=final_answer,
                run_directory=str(store.path), plan=plan,
                results=ordered_results, evaluations=evaluations,
            )
        except Exception as error:
            with suppress(Exception):
                store.update_manifest(manifest, status="failed", failure=str(error))
            with suppress(Exception):
                store.emit("run.failed", reason=str(error)[:2000])
            if isinstance(error, SwarmError):
                raise
            if isinstance(error, PlanValidationError):
                raise SwarmError(str(error)) from error
            raise SwarmError(str(error)) from error
