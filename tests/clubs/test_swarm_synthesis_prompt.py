from __future__ import annotations

import json
from pathlib import Path

from clubs.swarm import SwarmEngine, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.prompts import synthesis_prompt
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend

WITH_CAVEAT = json.dumps({
    "accepted": True, "score": 0.91, "findings": ["Claim about latency lacks a source"], "rationale": "ok",
})
MISSION = "Elenca 3 rischi di un'architettura a plugin"


def _run(tmp_path: Path, responses: list[str]):
    backend = FakeBackend(responses)
    engine = SwarmEngine(
        tmp_path, InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0),
    )
    return engine.run(MISSION), backend


def test_prompt_asks_for_the_answer_with_mission_first_and_last(tmp_path: Path) -> None:
    result, _ = _run(tmp_path, [PLAN, "Initial analysis text", ACCEPTED, "Refined plugin text", ACCEPTED, "Final"])
    prompt = synthesis_prompt(MISSION, result.plan, result.results, result.evaluations)
    assert prompt.index(MISSION) < 400, "mission must lead the prompt"
    assert prompt.rstrip().endswith(MISSION)
    assert "same language as the mission" in prompt and "Do NOT describe the process" in prompt
    assert "Initial analysis text" in prompt and "Refined plugin text" in prompt


def test_prompt_contains_no_process_shaped_material(tmp_path: Path) -> None:
    result, _ = _run(tmp_path, [PLAN, "Initial", WITH_CAVEAT, "Refined", ACCEPTED, "Final"])
    prompt = synthesis_prompt(MISSION, result.plan, result.results, result.evaluations)
    for forbidden in ("kernel_evidence", "result_sha256", "policy_accepted", "model_assessment", "0.91", "{\n"):
        assert forbidden not in prompt, forbidden


def test_results_are_titled_sections_in_plan_order_with_agent_ids(tmp_path: Path) -> None:
    result, _ = _run(tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"])
    prompt = synthesis_prompt(MISSION, result.plan, result.results, result.evaluations)
    titles = {task.id: task.title for task in result.plan.tasks}
    first, second = (f"### {r.task_id} - {titles[r.task_id]} (by {r.agent_id})" for r in result.results)
    assert prompt.index(first) < prompt.index(second)


def test_reviewer_findings_become_labelled_caveats_or_none(tmp_path: Path) -> None:
    result, _ = _run(tmp_path, [PLAN, "Initial", WITH_CAVEAT, "Refined", ACCEPTED, "Final"])
    prompt = synthesis_prompt(MISSION, result.plan, result.results, result.evaluations)
    assert "- T1: Claim about latency lacks a source" in prompt
    assert "not verified evidence" in prompt
    clean, _ = _run(tmp_path / "clean", [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"])
    assert prompt_tail(synthesis_prompt(MISSION, clean.plan, clean.results, clean.evaluations)).count("(none)") == 1


def prompt_tail(prompt: str) -> str:
    return prompt[prompt.index("REVIEWER CAVEATS"):]


def test_prompt_is_much_smaller_than_the_old_json_dump(tmp_path: Path) -> None:
    result, _ = _run(tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"])
    old_style = json.dumps({
        "mission": MISSION, "strategy": result.plan.strategy,
        "results": [r.model_dump(mode="json") for r in result.results],
        "evaluations": [e.model_dump(mode="json") for e in result.evaluations],
    }, indent=2)
    prompt = synthesis_prompt(MISSION, result.plan, result.results, result.evaluations)
    instructions = prompt.index("SPECIALIST MATERIAL")
    assert len(prompt) - instructions < 0.5 * len(old_style)


def test_engine_sends_the_new_prompt_for_ceo_synthesis(tmp_path: Path) -> None:
    result, backend = _run(tmp_path, [PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final answer"])
    assert result.final_answer == "Final answer"
    last = backend.prompts[-1]
    assert last.rstrip().endswith(f"Now write the final answer to the mission: {MISSION}")
    assert "Initial" in last and "Refined" in last
