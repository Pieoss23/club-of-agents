from __future__ import annotations

import json
from pathlib import Path

import pytest

from clubs.swarm import SwarmEngine, SwarmError, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.models import ModelAssessment
from clubs.swarm.prompts import repair_prompt
from clubs.swarm.structured import (
    StructuredOutputError, candidate_objects, parse_structured, strip_reasoning, strip_trailing_commas,
)
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend

GOOD = {"accepted": True, "score": 0.9, "findings": [], "rationale": "ok"}


def _parse(text: str):
    return parse_structured(text, ModelAssessment)


def test_direct_and_fenced_and_embedded() -> None:
    assert _parse(json.dumps(GOOD))[1] == "direct"
    assert _parse("```json\n" + json.dumps(GOOD) + "\n```")[1] == "fenced"
    assert _parse("Sure! Here you go: " + json.dumps(GOOD) + " Hope it helps.")[1] == "embedded"


def test_think_blocks_with_braces_are_ignored_even_when_unterminated() -> None:
    text = "<think>maybe {\"accepted\": false} hmm</think>\n" + json.dumps(GOOD)
    value, _ = _parse(text)
    assert value.accepted is True
    truncated = json.dumps(GOOD) + "<think>still thinking {\"accepted\": false"
    assert _parse(truncated)[0].accepted is True
    assert strip_reasoning("<THINK>x</THINK>y") == "y"


def test_last_valid_candidate_wins_over_echoed_example() -> None:
    example = {"accepted": True, "score": 0.85, "findings": [], "rationale": "example"}
    real = {"accepted": False, "score": 0.2, "findings": ["bad"], "rationale": "real"}
    value, _ = _parse(f"Format: {json.dumps(example)}\nMy verdict: {json.dumps(real)}")
    assert value.accepted is False and value.rationale == "real"


def test_trailing_commas_only_outside_strings() -> None:
    text = '{"accepted": true, "score": 0.9, "findings": ["a,]"], "rationale": "x,}",}'
    value, method = _parse(text)
    assert method == "lenient" and value.rationale == "x,}" and value.findings == ["a,]"]
    assert strip_trailing_commas('{"a": [1,2,],}') == '{"a": [1,2]}'


def test_invalid_candidates_yield_concise_field_errors() -> None:
    with pytest.raises(StructuredOutputError) as raised:
        _parse(json.dumps({"accepted": "maybe", "score": 7, "rationale": "x"}))
    message = str(raised.value)
    assert "accepted" in message and "score" in message and "\n- " in message
    assert "ValidationError" not in message
    with pytest.raises(StructuredOutputError, match="no JSON object"):
        _parse("no json here")
    with pytest.raises(StructuredOutputError):
        _parse("[1, 2, 3]")


def test_candidates_are_never_invented() -> None:
    assert candidate_objects("{broken") == []
    assert candidate_objects("") == []


def test_repair_prompt_is_bounded_and_drops_reasoning() -> None:
    prompt = repair_prompt("ORIGINAL", "<think>secret</think>" + "x" * 50_000, "- score: bad\n" * 500)
    assert "secret" not in prompt and "(truncated)" in prompt and len(prompt) < 9_000


def _engine(tmp_path: Path, responses) -> tuple[SwarmEngine, FakeBackend]:
    backend = FakeBackend(responses)
    return SwarmEngine(
        tmp_path, InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=1),
    ), backend


def test_engine_accepts_noisy_plan_without_repair_and_logs_normalization(tmp_path: Path) -> None:
    noisy = "<think>{draft}</think>Here is the plan:\n```json\n" + PLAN + "\n```"
    engine, backend = _engine(tmp_path, [noisy, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"])
    result = engine.run("Analyze architecture")
    assert len(backend.prompts) == 6
    events = [json.loads(l) for l in (Path(result.run_directory) / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    normalized = [e for e in events if e["type"] == "inference.normalized"]
    assert normalized and normalized[0]["method"] == "fenced"


def test_engine_repair_prompt_names_failing_fields_and_stays_bounded(tmp_path: Path) -> None:
    bad = json.dumps({"accepted": "nope", "score": 3, "rationale": "x" * 20_000})
    engine, backend = _engine(tmp_path, [PLAN, "Initial", bad, ACCEPTED, "Refined", ACCEPTED, "Final"])
    engine.run("Analyze architecture")
    repair = backend.prompts[3]
    assert "Fix exactly these problems" in repair and "accepted" in repair and "score" in repair
    assert len(repair) < 20_000


def test_engine_fails_clearly_after_repair_budget(tmp_path: Path) -> None:
    engine, backend = _engine(tmp_path, ["nonsense", "still nonsense"])
    with pytest.raises(SwarmError, match="ceo-plan did not return valid structured output"):
        engine.run("Analyze architecture")
    assert len(backend.prompts) == 2


def test_adversarial_input_is_bounded() -> None:
    import time

    started = time.monotonic()
    assert candidate_objects("{" * 100_000) == []
    assert candidate_objects("1," * 200_000 + "{") == []
    assert strip_trailing_commas("[1," + " " * 50_000 + "]") == "[1" + " " * 50_000 + "]"
    assert time.monotonic() - started < 2.0
    # a valid object after a bounded number of broken openers is still found
    assert candidate_objects("{ " * 100 + json.dumps(GOOD))
