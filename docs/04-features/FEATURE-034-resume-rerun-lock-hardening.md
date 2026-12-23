# FEATURE-034 — resume by re-execution and lock hardening

Follows the independent review of TASK-029..033 (two reproduced defects, several minor ones).

1. **Resume re-executes unverifiable-but-not-corrupt tasks.** A Ctrl+C during task evaluation left a result with
   no evaluation, which resume rejected forever (about half of all interrupts, since a task has two inferences).
   `RunRepository.plan_resume` now returns a `ResumePlan` (reusable prefix + invalidated tasks with reasons);
   the engine archives superseded artifacts and emits `task.invalidated`. See FEATURE-029 for the full rules.
2. **Race-free lock recovery.** Two processes recovering the same stale lock could both end up holding it
   (the second `unlink` removed the first's fresh lock). Fixed with atomic complete publication, a takeover
   mutex with identity re-verification, token-checked release. See FEATURE-030.
3. Lock acquisition moved inside the `try/finally` of `run`/`resume` (no leak window); Windows access-denied is
   "alive"; `PermissionError` on release is swallowed.
4. `structured.py`: bounded cost on adversarial input. `health.py`: `http.client` errors handled, URL credentials
   never printed. Inference-budget asymmetry documented.

## Behavior change

Previously rejected states (result without evaluation, stale evaluation after a retry-iteration crash, modified
result digest, policy-rejected task) now re-execute. The audit trail is preserved in `superseded/` and events.
Still rejected: unreadable artifacts, identifier mismatches, forged policy decisions, incomplete evidence,
legacy evaluations without digest.

## Known remaining limits (from the review, not addressed)

- Redirects in the provider preflight are followed. `result.iteration` and evidence contents are not validated
  on reuse. The digest binds evaluation to result, not to the inference journal.
- A re-executed task repeats its inference cost; a partially evaluated task is not continued.

## Rollback

Revert to `load_accepted_results` semantics (reject partial pairs) and the previous `locking.py`.
