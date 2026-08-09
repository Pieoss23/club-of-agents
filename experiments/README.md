# Evaluation harness

Compares the `club` CLI's deterministic control plane (Condition A,
`club_condition.py`) against a prompt-only multi-agent baseline (Condition B,
`baseline_condition.py`) on a small suite of synthetic coding tasks
(`experiments/tasks/`), per the thesis abstract's evaluation section.

This is thesis-evaluation tooling, not part of the `clubs` package -- it is not
pip-installed and ships nothing to end users.

## Running the harness

```bash
# Free: DummyProvider / a canned reply on both sides, no real subprocess calls.
python -m experiments.run_harness --provider dummy --trials 1

# Real: spends API credits, edits files unattended. Requires --yes or an
# interactive confirmation, mirroring club agent start's safety banner.
python -m experiments.run_harness --provider claude --trials 3
```

Each run appends one JSON-lines row per (task, condition, trial) to
`experiments/results/<timestamp>.jsonl`. Aggregate one or more results files
into a summary table:

```bash
python -m experiments.report experiments/results/20260728T120000Z.jsonl
```

## Tests

Harness tests live under `experiments/tests/` and run **separately** from the
main `clubs` test suite:

```bash
pytest experiments/tests/
```

`pyproject.toml`'s `testpaths = ["tests"]` is deliberately scoped to the
`clubs` package tests only -- this is intentional, not an oversight, so the
harness's own tests don't silently change the test count already cited for
`clubs` elsewhere. All harness tests use `provider_type="dummy"` or an
injected fake `run` callable; none spend API credits or spawn a real
`claude`/`codex` subprocess.
