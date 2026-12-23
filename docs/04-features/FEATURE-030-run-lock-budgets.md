# FEATURE-030 — run lock, latency accounting, and budgets

## Run lock

`run` and `resume` hold `<run>/.lock` (created with `O_EXCL`, containing pid, host, time) for their whole
duration and remove it in a `finally` block. `resume` takes the lock before reading any run state.

- Live holder, other host, or unreadable lock: refused (`cannot resume RUN-...: run is locked ...`);
  run bytes are untouched.
- Lock owned by a dead pid on the same host: replaced. Windows liveness uses `OpenProcess`/`GetExitCodeProcess`
  (never `os.kill`, which would terminate the process there).
- Inspection commands do not lock and stay byte-read-only.
- Limits: advisory, cooperating processes only; pid reuse can make a stale lock look live (safe direction);
  network filesystems are unsupported.

### Hardening (TASK-034, TASK-035)

The lock file is published atomically and complete (temp file + `os.link`). Stale recovery (dead pid, or an
unreadable lock older than 60 s) runs under a short `.lock.takeover` mutex that re-verifies the lock's identity,
so the loser of a recovery race never deletes the winner's lock; a takeover mutex older than 60 s is reclaimed.
`release` removes only a lock carrying its own token and never raises. On Windows, access-denied from the pid
probe counts as "alive".
On filesystems without hard links (FAT/exFAT, some SMB shares or bind mounts) publication falls back to `O_EXCL`
creation + write + fsync (a crash in that short window can leave an empty lock, recovered after the 60 s grace);
any failure to create the lock is reported as `RunLockedError`/`SwarmError`, never a raw `OSError`. An unreadable lock younger than 60 s blocks with a message naming the file to delete.

## Latency accounting

Each inference artifact gains `duration_seconds`, `prompt_chars`, `response_chars`; the `inference.completed`
event gains `duration_seconds`. Older artifacts without these fields remain valid.

## Budgets (opt-in, default off)

- `max_run_seconds`: wall-clock limit per process invocation (a resume gets a fresh allowance).
- `max_inferences`: total inferences in the run, counted across resumes.

Both are checked before an inference starts and fail the run with a clear error; they are part of the
persisted policy, so resuming with a changed budget is rejected as a policy mismatch (raise it by starting a
new run). In-flight inference is not interrupted.

Asymmetry: `max_inferences` counts inferences already on disk, so a run stopped by an exhausted inference budget
stops again immediately on every resume (the policy cannot be changed); start a new run to get a new budget.
`max_run_seconds` restarts at every resume.

## Rollback

Remove `locking.py`, the lock calls in `engine.py`, and the two optional policy fields. Existing run
directories are unaffected (the new fields are optional on read).
