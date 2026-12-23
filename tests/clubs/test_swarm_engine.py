from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from clubs.swarm import SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager


PLAN = json.dumps({
    "strategy": "Analyze independently, then pass the first result to a critical reviewer.",
    "agents": [
        {"id": "analyst", "role": "Architecture analyst", "objective": "Analyze architectural strengths and weaknesses."},
        {"id": "critic", "role": "Critical reviewer", "objective": "Challenge the analysis and refine recommendations."},
    ],
    "tasks": [
        {
            "id": "T1", "title": "Analyze architecture",
            "objective": "Identify architectural strengths, weaknesses, and material risks.",
            "assigned_agent": "analyst", "dependencies": [],
            "expected_output": "A concise architecture assessment with priorities.",
        },
        {
            "id": "T2", "title": "Review recommendations",
            "objective": "Review the architecture assessment and produce refined recommendations.",
            "assigned_agent": "critic", "dependencies": ["T1"],
            "expected_output": "A prioritized and evidence-aware recommendation set.",
        },
    ],
})
ACCEPTED = json.dumps({"accepted": True, "score": 0.9, "findings": [], "rationale": "Meets the requested scope."})


@dataclass
class FakeBackend:
    responses: list[str]
    provider_name: str = "fake"
    model: str = "fake-model"
    prompts: list[str] = field(default_factory=list)

    timeouts: list[int] = field(default_factory=list)

    def complete(self, prompt: str, *, timeout_seconds: int) -> str:
        self.prompts.append(prompt)
        self.timeouts.append(timeout_seconds)
        if not self.responses:
            raise AssertionError("unexpected inference call")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def _engine(tmp_path: Path, responses: list[str]) -> tuple[SwarmEngine, FakeBackend, ResourceManager]:
    backend = FakeBackend(responses)
    resources = ResourceManager(max_concurrent_inferences=1)
    router = InferenceRouter(backend=backend, resources=resources)
    return SwarmEngine(tmp_path, router, policy=SwarmPolicy(max_plan_retries=0)), backend, resources


def test_complete_run_persists_trace_memory_results_and_final(tmp_path: Path) -> None:
    engine, backend, resources = _engine(
        tmp_path, [PLAN, "Initial assessment", ACCEPTED, "Refined recommendations", ACCEPTED, "Final CEO synthesis"],
    )

    result = engine.run("Analyze this architecture and propose improvements")

    run_dir = Path(result.run_directory)
    assert result.final_answer == "Final CEO synthesis"
    assert json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))["status"] == "completed"
    assert (run_dir / "plan.json").is_file()
    assert (run_dir / "agents/analyst/memory.jsonl").is_file()
    assert (run_dir / "tasks/T2/result.json").is_file()
    evaluation = json.loads((run_dir / "tasks/T2/evaluation.json").read_text(encoding="utf-8"))
    assert evaluation["model_assessment"]["accepted"] is True
    assert evaluation["policy_accepted"] is True
    assert evaluation["test_evidence"] == []
    assert {item["kind"] for item in evaluation["kernel_evidence"]} == {
        "schema_validation", "dependency_delivery", "inference_completion", "artifact_persistence",
    }
    assert "Initial assessment" in backend.prompts[3]
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert events[-1]["type"] == "run.completed"
    assert resources.peak_active == 1
    assert set(backend.timeouts) == {600}


def test_rejected_result_is_revised_with_bounded_iteration(tmp_path: Path) -> None:
    rejected = json.dumps({
        "accepted": False, "score": 0.3,
        "findings": ["Add concrete risks"], "rationale": "Too vague.",
    })
    engine, backend, _ = _engine(
        tmp_path,
        [PLAN, "Vague assessment", rejected, "Assessment with concrete risks", ACCEPTED,
         "Reviewed recommendations", ACCEPTED, "Final"],
    )

    result = engine.run("Analyze architecture")

    assert result.results[0].iteration == 2
    assert "Add concrete risks" in backend.prompts[3]


def test_invalid_dag_fails_and_persists_terminal_state(tmp_path: Path) -> None:
    invalid = json.loads(PLAN)
    invalid["tasks"][0]["dependencies"] = ["T2"]
    engine, _, _ = _engine(tmp_path, [json.dumps(invalid)])

    with pytest.raises(SwarmError, match="cycle"):
        engine.run("Analyze architecture")

    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "failed"
    assert "cycle" in manifest["failure"]


def test_kernel_rejects_inconsistent_low_score_approval(tmp_path: Path) -> None:
    low_score = json.dumps({
        "accepted": True, "score": 0.0, "findings": [],
        "rationale": "Claims approval despite a zero score.",
    })
    engine, _, _ = _engine(tmp_path, [PLAN, "First", low_score, "Revision", low_score])

    with pytest.raises(SwarmError, match="below the kernel policy threshold"):
        engine.run("Analyze architecture")

    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    evaluation = json.loads((run_dir / "tasks/T1/evaluation.json").read_text(encoding="utf-8"))
    assert evaluation["model_assessment"]["accepted"] is True
    assert evaluation["policy_accepted"] is False


def test_empty_mission_is_rejected_before_creating_a_run(tmp_path: Path) -> None:
    engine, _, _ = _engine(tmp_path, [])
    with pytest.raises(SwarmError, match="must not be empty"):
        engine.run("   ")
    assert not (tmp_path / ".clubs/swarm/runs").exists()


def test_structured_output_gets_one_bounded_repair(tmp_path: Path) -> None:
    backend = FakeBackend([
        "not json", PLAN, "Initial assessment", ACCEPTED,
        "Refined recommendations", ACCEPTED, "Final",
    ])
    resources = ResourceManager(max_concurrent_inferences=1)
    engine = SwarmEngine(
        tmp_path, InferenceRouter(backend=backend, resources=resources),
        policy=SwarmPolicy(max_plan_retries=1),
    )

    result = engine.run("Analyze architecture")

    assert result.final_answer == "Final"
    assert "failed strict JSON schema validation" in backend.prompts[1]


def test_global_event_forwarding_failure_is_local_audit_not_run_failure(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("clubs.swarm.storage.messaging.emit_event", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("locked")))
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial assessment", ACCEPTED, "Refined recommendations", ACCEPTED, "Final"],
    )

    result = engine.run("Analyze architecture")

    events_path = Path(result.run_directory) / "events.jsonl"
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    assert any(event["type"] == "event.forwarding_failed" for event in events)
    assert json.loads((Path(result.run_directory) / "manifest.json").read_text(encoding="utf-8"))["status"] == "completed"


def test_router_resources_cannot_exceed_kernel_policy(tmp_path: Path) -> None:
    backend = FakeBackend([])
    router = InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=2))
    with pytest.raises(SwarmError, match="concurrency exceeds"):
        SwarmEngine(tmp_path, router, policy=SwarmPolicy(max_concurrent_inferences=1))


def test_failed_run_resumes_without_replaying_accepted_task(tmp_path: Path) -> None:
    engine, first_backend, _ = _engine(
        tmp_path, [PLAN, "Initial assessment", ACCEPTED, RuntimeError("provider offline")],
    )
    with pytest.raises(SwarmError, match="provider offline"):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    run_id = run_dir.name
    events_before = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]

    resumed_engine, resumed_backend, _ = _engine(
        tmp_path, ["Refined recommendations", ACCEPTED, "Recovered final"],
    )
    result = resumed_engine.resume(run_id)

    assert result.run_id == run_id
    assert result.final_answer == "Recovered final"
    assert len(result.results) == 2
    assert len(first_backend.prompts) == 4
    assert len(resumed_backend.prompts) == 3
    assert "Task T2" in resumed_backend.prompts[0]
    assert "Initial assessment" in resumed_backend.prompts[0]
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert len(events) > len(events_before)
    assert any(event["type"] == "run.resumed" for event in events)
    assert any(event["type"] == "task.reused" and event["task_id"] == "T1" for event in events)
    assert json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))["status"] == "completed"
    assert len(list((run_dir / "inference").glob("*.json"))) == 6


def test_completed_run_cannot_be_resumed(tmp_path: Path) -> None:
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"],
    )
    result = engine.run("Analyze architecture")
    resume_engine, _, _ = _engine(tmp_path, [])
    with pytest.raises(SwarmError, match="already completed"):
        resume_engine.resume(result.run_id)


def test_result_without_evaluation_is_reexecuted_and_old_artifact_archived(tmp_path: Path) -> None:
    engine, _, _ = _engine(tmp_path, [PLAN, "Initial result", RuntimeError("evaluation offline")])
    with pytest.raises(SwarmError, match="evaluation offline"):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    assert (run_dir / "tasks/T1/result.json").is_file() and not (run_dir / "tasks/T1/evaluation.json").exists()

    resume_engine, backend, _ = _engine(
        tmp_path, ["Redone T1", ACCEPTED, "Refined", ACCEPTED, "Final after rerun"],
    )
    result = resume_engine.resume(run_dir.name)

    assert result.final_answer == "Final after rerun" and len(backend.prompts) == 5
    assert json.loads((run_dir / "tasks/T1/result.json").read_text(encoding="utf-8"))["content"] == "Redone T1"
    archived = json.loads((run_dir / "tasks/T1/superseded/001-result.json").read_text(encoding="utf-8"))
    assert archived["content"] == "Initial result"
    events = [json.loads(l) for l in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    invalidated = [e for e in events if e["type"] == "task.invalidated"]
    assert [e["task_id"] for e in invalidated] == ["T1"]
    assert "without evaluation" in invalidated[0]["reason"] and invalidated[0]["archived"] == ["superseded/001-result.json"]
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))


def test_synthesis_failure_reuses_all_tasks_and_only_retries_synthesis(tmp_path: Path) -> None:
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, RuntimeError("synthesis offline")],
    )
    with pytest.raises(SwarmError, match="synthesis offline"):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    resumed_engine, backend, _ = _engine(tmp_path, ["Recovered synthesis"])

    result = resumed_engine.resume(run_dir.name)

    assert result.final_answer == "Recovered synthesis"
    assert len(backend.prompts) == 1
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [event["task_id"] for event in events if event["type"] == "task.reused"] == ["T1", "T2"]


def test_resume_rejects_policy_change_without_mutating_run(tmp_path: Path) -> None:
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("provider offline")],
    )
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    before = (run_dir / "events.jsonl").read_bytes()
    backend = FakeBackend([])
    incompatible = SwarmEngine(
        tmp_path,
        InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0, max_tasks=11),
    )

    with pytest.raises(SwarmError, match="policy does not match"):
        incompatible.resume(run_dir.name)

    assert (run_dir / "events.jsonl").read_bytes() == before
    assert backend.prompts == []


def test_result_modified_after_evaluation_is_never_reused_but_rerun_and_archived(tmp_path: Path) -> None:
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("provider offline")],
    )
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    result_path = run_dir / "tasks/T1/result.json"
    persisted = json.loads(result_path.read_text(encoding="utf-8"))
    persisted["content"] = "Tampered after evaluation"
    result_path.write_text(json.dumps(persisted), encoding="utf-8")
    resume_engine, backend, _ = _engine(
        tmp_path, ["Honest T1", ACCEPTED, "Refined", ACCEPTED, "Final"],
    )

    result = resume_engine.resume(run_dir.name)

    assert result.results[0].content == "Honest T1"
    assert "Tampered after evaluation" not in "".join(backend.prompts)
    archived = json.loads((run_dir / "tasks/T1/superseded/001-result.json").read_text(encoding="utf-8"))
    assert archived["content"] == "Tampered after evaluation"
    events = [json.loads(l) for l in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert "digest does not match" in next(e for e in events if e["type"] == "task.invalidated")["reason"]


def test_resume_recalculates_and_rejects_forged_policy_acceptance(tmp_path: Path) -> None:
    rejected = json.dumps({
        "accepted": False, "score": 0.1, "findings": ["Insufficient evidence"], "rationale": "Reject.",
    })
    backend = FakeBackend([PLAN, "Weak result", rejected])
    policy = SwarmPolicy(max_plan_retries=0, max_task_iterations=1)
    engine = SwarmEngine(
        tmp_path,
        InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=policy,
    )
    with pytest.raises(SwarmError, match="was rejected"):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    evaluation_path = run_dir / "tasks/T1/evaluation.json"
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
    evaluation["policy_accepted"] = True
    evaluation["policy_reasons"] = []
    evaluation_path.write_text(json.dumps(evaluation), encoding="utf-8")
    resume_backend = FakeBackend([])
    resume_engine = SwarmEngine(
        tmp_path,
        InferenceRouter(backend=resume_backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=policy,
    )

    with pytest.raises(SwarmError, match="does not match kernel policy"):
        resume_engine.resume(run_dir.name)

    assert resume_backend.prompts == []


def test_v20_evaluation_without_result_digest_is_inspectable_but_not_resumable(tmp_path: Path) -> None:
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("provider offline")],
    )
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    evaluation_path = run_dir / "tasks/T1/evaluation.json"
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
    evaluation.pop("result_sha256")
    evaluation_path.write_text(json.dumps(evaluation), encoding="utf-8")
    resume_engine, backend, _ = _engine(tmp_path, [])

    with pytest.raises(SwarmError, match="has no result digest"):
        resume_engine.resume(run_dir.name)

    assert backend.prompts == []


def test_resume_requires_complete_kernel_evidence_set(tmp_path: Path) -> None:
    engine, _, _ = _engine(
        tmp_path, [PLAN, "Initial", ACCEPTED, RuntimeError("provider offline")],
    )
    with pytest.raises(SwarmError):
        engine.run("Analyze architecture")
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    evaluation_path = run_dir / "tasks/T1/evaluation.json"
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
    evaluation["kernel_evidence"] = evaluation["kernel_evidence"][:-1]
    evaluation_path.write_text(json.dumps(evaluation), encoding="utf-8")
    resume_engine, backend, _ = _engine(tmp_path, [])

    with pytest.raises(SwarmError, match="required kernel evidence set"):
        resume_engine.resume(run_dir.name)

    assert backend.prompts == []
