# FEATURE-035 — fixes from the TASK-034 independent review

1. **Locks on filesystems without hard links.** `os.link` failures other than `FileExistsError` fall back to
   `O_EXCL` + write + fsync; failure to create a lock at all is a `RunLockedError` (so `resume` reports a clean
   `SwarmError`, `run` a normal failure) instead of a raw `OSError`.
2. **Archive numbering cannot overwrite evidence.** One batch number (highest existing + 1, across result and
   evaluation) replaces `count + 1`; gaps and half-finished batches are safe.
3. **Audit event first.** `task.invalidated` is emitted before superseded files move (`prepare_archive` ->
   `emit` -> `apply_archive`). A crash between emit and move leaves every file in place and the next resume
   emits an honest duplicate event.

## Known limits (from the review, intentionally not changed)

- Stale-mutex reclaim in `.lock.takeover` can still race when a *crashed* mutex holder coincides with two
  simultaneous recoverers.
- A modified `result.json` is re-executed with only the `task.invalidated` event as trace; nothing is signed.
- Tasks after the first re-executed one are archived without being read, and their old `input.json` remains
  until they re-run.
- `test_exactly_one_thread_wins_a_stale_lock_race` may be flaky on Windows when a reader holds `.lock` open
  (`PermissionError` on unlink), and threads cannot exercise cross-process pid semantics.

## Rollback

Revert the three changes in `locking.py`, `storage.py` and `engine.py`; no persisted format changed.
