"""Deterministic recovery of one typed JSON object from model text.

The model proposes; this module only extracts candidates. The caller's Pydantic model and the kernel
policy remain the sole authority on acceptance. No candidate is ever invented: every returned object
appears (modulo trailing commas) verbatim in the model response.
"""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

ModelT = TypeVar("ModelT", bound=BaseModel)

MAX_REPAIR_RESPONSE_CHARS = 4000
MAX_ERROR_CHARS = 1200
MAX_FAILED_DECODES = 256  # bounds the cost of adversarial input such as tens of thousands of "{"
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE = re.compile(r"```[A-Za-z0-9_-]*\s*\n(.*?)```", re.DOTALL)
_DECODER = json.JSONDecoder()


class StructuredOutputError(ValueError):
    """No candidate in the response satisfied the expected schema."""


def strip_reasoning(text: str) -> str:
    """Drop closed <think> blocks and an unterminated trailing one (truncated reasoning)."""
    text = _THINK.sub("", text)
    lowered = text.lower()
    start = lowered.rfind("<think>")
    if start != -1:
        text = text[:start]
    return text.strip()


def strip_trailing_commas(text: str) -> str:
    """Remove commas directly before } or ] outside JSON strings."""
    out: list[str] = []
    in_string = escaped = False
    for index, char in enumerate(text):
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == ",":
            lookahead = index + 1
            while lookahead < len(text) and text[lookahead].isspace():
                lookahead += 1
            if lookahead < len(text) and text[lookahead] in "}]":
                continue
        out.append(char)
    return "".join(out)


def _objects_in(text: str) -> list[dict]:
    """Outermost JSON objects in text, in order, skipping over each decoded object."""
    found: list[dict] = []
    position = 0
    failures = 0
    while True:
        start = text.find("{", position)
        if start == -1:
            return found
        try:
            value, consumed = _DECODER.raw_decode(text, start)
        except json.JSONDecodeError:
            failures += 1
            if failures >= MAX_FAILED_DECODES:
                return found
            position = start + 1
            continue
        if isinstance(value, dict):
            found.append(value)
        position = consumed


def candidate_objects(text: str) -> list[tuple[str, dict]]:
    """Ordered (method, object) candidates: whole text, fenced blocks, embedded objects, lenient."""
    cleaned = strip_reasoning(text)
    candidates: list[tuple[str, dict]] = []
    seen: set[str] = set()

    def add(method: str, value: dict) -> None:
        key = json.dumps(value, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            candidates.append((method, value))

    try:
        whole = json.loads(cleaned)
        if isinstance(whole, dict):
            add("direct", whole)
    except json.JSONDecodeError:
        pass
    for block in _FENCE.findall(cleaned):
        for value in _objects_in(block):
            add("fenced", value)
    for value in _objects_in(cleaned):
        add("embedded", value)
    if not candidates:
        lenient = strip_trailing_commas(cleaned)
        for value in _objects_in(lenient):
            add("lenient", value)
    return candidates


def summarize_validation_error(error: ValidationError, limit: int = MAX_ERROR_CHARS) -> str:
    lines = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "(root)"
        lines.append(f"- {location}: {item['msg']}")
    text = "\n".join(lines)
    return text if len(text) <= limit else text[:limit] + "\n- ...(truncated)"


def parse_structured(text: str, model_type: type[ModelT]) -> tuple[ModelT, str]:
    """Return (validated model, extraction method) or raise StructuredOutputError."""
    candidates = candidate_objects(text)
    if not candidates:
        raise StructuredOutputError(f"no JSON object found in response: {strip_reasoning(text)[:200]!r}")
    first_error = ""
    # The final answer follows any echoed example, so prefer the last valid candidate.
    for method, value in reversed(candidates):
        try:
            return model_type.model_validate(value), method
        except ValidationError as error:
            first_error = first_error or summarize_validation_error(error)
    raise StructuredOutputError(first_error)
