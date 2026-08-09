"""Entrypoint: run every task under every condition, `--trials` times each, and
append one JSON-lines row per run to experiments/results/<timestamp>.jsonl.

    python -m experiments.run_harness --provider dummy --trials 1   # free, sanity check
    python -m experiments.run_harness --provider claude --trials 3  # real, costs API credits

`--provider dummy` (the default) never invokes a real subprocess for the LLM calls
themselves -- DummyProvider on the club side, a canned reply on the baseline side --
so the harness plumbing is always exercisable at zero cost. Any other provider spends
real API credits and edits files unattended; this script requires `--yes` to proceed
with one of those, mirroring `club agent start`'s existing safety banner.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from experiments.baseline_condition import run_baseline_condition
from experiments.club_condition import run_club_condition
from experiments.tasks import ALL_TASKS

REPO_ROOT = Path(__file__).resolve().parent.parent
STARTER_REPO = REPO_ROOT / "experiments" / "starter_repo"
RESULTS_DIR = REPO_ROOT / "experiments" / "results"

CONDITIONS = {
    "club": run_club_condition,
    "baseline": run_baseline_condition,
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", choices=["dummy", "claude", "codex"], default="dummy")
    parser.add_argument("--trials", type=int, default=1, help="repetitions per (task, condition)")
    parser.add_argument("--tasks", nargs="*", default=None, help="task ids to run (default: all)")
    parser.add_argument("--conditions", nargs="*", choices=list(CONDITIONS), default=list(CONDITIONS))
    parser.add_argument("--max-rounds-club", type=int, default=20)
    parser.add_argument("--max-rounds-baseline", type=int, default=6)
    parser.add_argument("--provider-timeout", type=int, default=600)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--yes", action="store_true", help="skip the real-provider confirmation prompt")
    return parser.parse_args(argv)


def _select_tasks(task_ids: list[str] | None):
    if task_ids is None:
        return list(ALL_TASKS)
    by_id = {task.id: task for task in ALL_TASKS}
    unknown = [task_id for task_id in task_ids if task_id not in by_id]
    if unknown:
        raise SystemExit(f"Unknown task id(s): {', '.join(unknown)}. Known: {', '.join(by_id)}")
    return [by_id[task_id] for task_id in task_ids]


def _confirm_real_provider(provider: str, trial_count: int) -> None:
    print(
        f"WARNING: --provider {provider} invokes a real, unattended AI CLI subprocess "
        f"for every one of {trial_count} runs. It can edit files and run shell commands, "
        "and it will spend real API credits."
    )
    answer = input("Type 'yes' to proceed: ").strip().lower()
    if answer != "yes":
        raise SystemExit("Aborted.")


def run(args: argparse.Namespace) -> Path:
    tasks = _select_tasks(args.tasks)
    total_runs = len(tasks) * len(args.conditions) * args.trials
    if args.provider != "dummy" and not args.yes:
        _confirm_real_provider(args.provider, total_runs)

    output = args.output or RESULTS_DIR / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open("a", encoding="utf-8") as results_file:
        for task in tasks:
            for condition_name in args.conditions:
                condition_fn = CONDITIONS[condition_name]
                max_rounds = args.max_rounds_club if condition_name == "club" else args.max_rounds_baseline
                for trial in range(1, args.trials + 1):
                    print(f"[{task.id} / {condition_name} / trial {trial}] running...")
                    scratch = Path(tempfile.mkdtemp(prefix=f"harness-{task.id}-{condition_name}-"))
                    started = time.monotonic()
                    try:
                        result = condition_fn(
                            task, scratch, STARTER_REPO,
                            provider_type=args.provider, provider_timeout=args.provider_timeout,
                            max_rounds=max_rounds,
                        )
                    finally:
                        elapsed = time.monotonic() - started

                    row = result.to_row(
                        task_id=task.id, condition=condition_name, trial=trial,
                        provider=args.provider, wall_clock_seconds=round(elapsed, 2),
                    )
                    results_file.write(json.dumps(row) + "\n")
                    results_file.flush()
                    print(f"  -> success={result.success} evidence={result.evidence!r}")

                    if args.provider == "dummy":
                        shutil.rmtree(scratch, ignore_errors=True)

    print(f"\nResults written to {output}")
    return output


def main(argv: list[str] | None = None) -> None:
    run(parse_args(argv))


if __name__ == "__main__":
    main()
