# FEATURE-033 — cancellation

- New terminal-but-resumable manifest status `cancelled`; new event `run.cancelled` (`reason`: `interrupt` or `request`).
- `SwarmEngine.cancel()` sets a sticky flag checked before every inference and at every task boundary; it raises
  `SwarmCancelled` (a `SwarmError`). An in-flight inference is not interrupted.
- `KeyboardInterrupt` during `run`/`resume` is converted to `SwarmCancelled`; the original traceback is dropped.
- The lock is always released; accepted tasks are reused on resume (`run.resumed.prior_status == "cancelled"`).
- CLI: exit code 130 and a resume hint.

## Limits

- On Windows a blocking HTTP read may not be interrupted by Ctrl+C until the response arrives or the
  inference timeout elapses; press Ctrl+C again or lower `--timeout`.
- An interrupt landing between writing `result.json` and `evaluation.json` leaves a partial pair, which resume
  still rejects as ambiguous (crash-safe cancellation remains roadmap work). Interrupts during inference, the
  common case, are safe.
- Cancel-before-plan is not resumable.
- Older CoA versions cannot read a manifest with status `cancelled`.

## Rollback

Remove `SwarmCancelled`, the `cancel`/`_check_cancelled` hooks, the `KeyboardInterrupt` handlers, and the CLI handler.
