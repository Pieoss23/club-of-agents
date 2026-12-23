# TASK-037 test evidence

- Date: 2026-12-23; Windows 11; CPython 3.12.12 (`.venv`); branch `agent/runtime/TASK-037-synthesis-quality`
- `pytest -o addopts=""`: **277 passed**; `pytest experiments/tests`: **22 passed**
- New `tests/clubs/test_swarm_synthesis_prompt.py` (6): mission first and last, no process-shaped material
  (kernel_evidence, hashes, scores, JSON), titled sections in plan order, caveats or `(none)`, size well below the
  old JSON dump, engine sends the new prompt. All 6 fail against the previous prompt.
- Live A/B on qwen3:8b with the saved run's data: old answer summarized assessments; new answer listed exactly three
  risks (18 s, 16,603-char prompt vs 36,776). Single sample. Language was mixed (IT/EN/PT).
