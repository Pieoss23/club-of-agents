from __future__ import annotations

import json
from pathlib import Path

import pytest

from clubs.swarm import SwarmCancelled, SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.policy import PolicyEngine
from clubs.swarm.prompts import planning_prompt, resize_prompt
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend

SMALL = json.loads(PLAN)


def _big(tasks: int = 6) -> dict:
    plan = json.loads(PLAN)
    plan["agents"].append({"id": "extra", "role": "Extra reviewer", "objective": "Cover additional ground."})
    owners = ["analyst", "critic", "extra"]
    plan["tasks"] = [
        {
            "id": f"T{i}", "title": f"Task number {i}", "objective": f"Perform analysis step number {i}.",
            "assigned_agent": owners[(i - 1) % 3], "dependencies": [], "expected_output": "A short text.",
        }
        for i in range(1, tasks + 1)
    ]
    return plan


def _engine(tmp_path: Path, responses, **policy) -> tuple[SwarmEngine, FakeBackend]:
    backend = FakeBackend(responses)
    return SwarmEngine(
        tmp_path, InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0, **policy),
    ), backend


def _events(tmp_path: Path) -> list[dict]:
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    return [json.loads(l) for l in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def _types(tmp_path: Path) -> list[str]:
    return [e["type"] for e in _events(tmp_path)]


def _plan_on_disk(tmp_path: Path) -> dict:
    run_dir = next((tmp_path / ".clubs/swarm/runs").iterdir())
    return json.loads((run_dir / "plan.json").read_text(encoding="utf-8"))


TAIL = ["Initial", ACCEPTED, "Refined", ACCEPTED, "Final"]


# ---- recommended size ---------------------------------------------------------------------------------------
def test_recommended_size_grows_with_mission_and_respects_hard_limits() -> None:
    engine = PolicyEngine(SwarmPolicy())
    assert engine.recommended_plan_size("Elenca 3 rischi di un'architettura a plugin") == (3, 4)
    assert engine.recommended_plan_size(" ".join(["word"] * 40)) == (4, 7)
    assert engine.recommended_plan_size(" ".join(["word"] * 200)) == (5, 12)
    tight = PolicyEngine(SwarmPolicy(max_agents=2, max_tasks=2))
    assert tight.recommended_plan_size("short mission") == (2, 2)
    assert PolicyEngine(SwarmPolicy(plan_sizing="max")).recommended_plan_size("short") == (5, 12)


# ---- prompts --------------------------------------------------------------------------------------------------
def test_planning_prompt_states_target_and_forbids_summary_tasks() -> None:
    prompt = planning_prompt("m", min_agents=2, max_agents=5, max_tasks=12, recommended_agents=3, recommended_tasks=4)
    assert "at most 3 agents and 4 tasks" in prompt and "Do NOT create tasks that only summarize" in prompt
    assert "same language as the mission" in prompt
    bare = planning_prompt("m", min_agents=2, max_agents=5, max_tasks=12)
    assert "aim for at most" not in bare and "Do NOT create tasks that only summarize" in bare


def test_resize_prompt_reports_sizes_and_embeds_the_plan() -> None:
    from clubs.swarm.models import CEOPlan

    plan = CEOPlan.model_validate(_big())
    prompt = resize_prompt("ORIGINAL", plan, 3, 4)
    assert "3 agents and 6 tasks" in prompt and "at most 3 agents and 4 tasks" in prompt
    assert "ORIGINAL" in prompt and '"Task number 6"' in prompt


# ---- engine behavior ------------------------------------------------------------------------------------------
def test_plan_within_recommendation_costs_no_extra_inference(tmp_path: Path) -> None:
    engine, backend = _engine(tmp_path, [PLAN, *TAIL])
    engine.run("Analyze architecture")
    assert len(backend.prompts) == 6 and "plan.oversized" not in _types(tmp_path)


def test_oversized_plan_is_shrunk_once_and_the_smaller_plan_is_used(tmp_path: Path) -> None:
    engine, backend = _engine(tmp_path, [json.dumps(_big()), PLAN, *TAIL])
    result = engine.run("Analyze architecture")
    assert len(backend.prompts) == 7 and "Your plan is larger" in backend.prompts[1]
    assert len(result.plan.tasks) == 2 and len(_plan_on_disk(tmp_path)["tasks"]) == 2
    events = _events(tmp_path)
    assert next(e for e in events if e["type"] == "plan.oversized")["tasks"] == 6
    resized = next(e for e in events if e["type"] == "plan.resized")
    assert (resized["tasks_before"], resized["tasks_after"]) == (6, 2)
    assert [e["type"] for e in events].count("plan.validated") == 1


@pytest.mark.parametrize("replacement", [
    pytest.param(json.dumps(_big()), id="same-size"),
    pytest.param(json.dumps(_big(8)), id="bigger"),
    pytest.param("this is not json at all", id="garbage"),
])
def test_failed_or_useless_shrink_keeps_the_original_valid_plan(tmp_path: Path, replacement: str) -> None:
    engine, _ = _engine(tmp_path, [json.dumps(_big()), replacement, "T1", ACCEPTED, "T2", ACCEPTED, "T3", ACCEPTED,
                                   "T4", ACCEPTED, "T5", ACCEPTED, "T6", ACCEPTED, "Final"])
    result = engine.run("Analyze architecture")
    assert len(result.plan.tasks) == 6 and result.final_answer == "Final"
    assert "plan.resize_rejected" in _types(tmp_path) and "plan.resized" not in _types(tmp_path)


def test_shrink_that_violates_the_dag_is_rejected(tmp_path: Path) -> None:
    broken = json.loads(PLAN)
    broken["tasks"][0]["dependencies"] = ["T2"]  # T1 <-> T2 cycle
    engine, _ = _engine(tmp_path, [json.dumps(_big()), json.dumps(broken), "T1", ACCEPTED, "T2", ACCEPTED, "T3",
                                   ACCEPTED, "T4", ACCEPTED, "T5", ACCEPTED, "T6", ACCEPTED, "Final"])
    result = engine.run("Analyze architecture")
    assert len(result.plan.tasks) == 6
    reasons = [e["reason"] for e in _events(tmp_path) if e["type"] == "plan.resize_rejected"]
    assert len(reasons) == 1 and "cycle" in reasons[0].lower()


def test_plan_sizing_max_disables_the_shrink_attempt(tmp_path: Path) -> None:
    engine, backend = _engine(
        tmp_path, [json.dumps(_big()), "T1", ACCEPTED, "T2", ACCEPTED, "T3", ACCEPTED, "T4", ACCEPTED, "T5", ACCEPTED,
                   "T6", ACCEPTED, "Final"], plan_sizing="max",
    )
    engine.run("Analyze architecture")
    assert "plan.oversized" not in _types(tmp_path) and "aim for at most" not in backend.prompts[0]


def test_interrupt_during_shrink_cancels_instead_of_being_swallowed(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path, [json.dumps(_big()), KeyboardInterrupt()])
    with pytest.raises(SwarmCancelled):
        engine.run("Analyze architecture")
    assert _types(tmp_path)[-1] == "run.cancelled"


def test_shrink_inference_counts_toward_the_inference_budget(tmp_path: Path) -> None:
    engine, backend = _engine(tmp_path, [json.dumps(_big()), PLAN, "never"], max_inferences=2)
    with pytest.raises(SwarmError, match="inference budget exhausted"):
        engine.run("Analyze architecture")
    assert len(backend.prompts) == 2
