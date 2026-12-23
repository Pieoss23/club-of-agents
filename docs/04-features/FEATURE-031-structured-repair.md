# FEATURE-031 — deterministic structured-output recovery

## Problem

Local models wrap JSON in prose, Markdown fences, `<think>` reasoning that itself contains braces, or emit
trailing commas. The v2.0 parser took everything from the first `{` to the last `}`, which failed on
these cases and wasted a (slow) repair inference; the repair prompt also echoed unbounded text and raw
Pydantic errors.

## Behavior (`clubs.swarm.structured`)

Candidates are extracted deterministically, in this order: whole text, fenced blocks, outermost embedded
objects (`raw_decode`), and only if none exist a trailing-comma-tolerant pass. Closed and unterminated
`<think>` blocks are removed first. Each candidate is validated by the caller's strict Pydantic model; the
**last** valid candidate wins, so an echoed example followed by the real answer picks the real answer.
Nothing is invented or "fixed" beyond trailing commas, and the kernel policy still decides acceptance.

When extraction was not `direct`, an `inference.normalized` event records the method. Failures raise
`StructuredOutputError` with a concise `field: message` list (not a raw Pydantic dump).

## Repair prompt

Lists only the failing fields, strips reasoning, truncates the invalid response (4000 chars) and the error
text (1200 chars), and demands a single JSON object. The repair budget (`max_plan_retries`) is unchanged.

## Limits

Single-quoted JSON, comments, and truncated objects are not repaired (they go to the model repair attempt).
Non-object top-level JSON is rejected. If a model emits two conflicting valid objects, the last is used.

## Cost bounds (TASK-034)

Embedded-object scanning gives up after 256 failed decodes and the trailing-comma pass is linear, so hostile input
(e.g. 100,000 `{`) costs milliseconds, not seconds.

## Rollback

Restore the previous `_structured` body to call `parse_json_response` and the old `repair_prompt`.
