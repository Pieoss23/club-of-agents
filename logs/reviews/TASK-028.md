# TASK-028 independent review

## Architecture and security

Initial decision: changes requested.

Blocking findings:

1. programmatic routers could exceed policy timeout/concurrency;
2. global event-journal failure could interrupt or mask a run.

Resolution verified:

- every inference receives an explicit kernel deadline;
- Ollama applies the lower backend/policy timeout;
- the kernel rejects resource configurations exceeding policy;
- the run-local journal is authoritative and global forwarding is best-effort;
- terminal persistence cannot mask the original exception;
- run IDs and artifact paths are containment-validated.

Final decision: **approved; no blocking findings**.

## Test and reliability

Initial decision: changes requested on the same timeout and audit blockers.

Resolution verified with focused tests for structured repair, resource mismatch, low-score approval,
global event failure, and full regression.

Final decision: **approved; no blocking findings**.

Non-blocking limitations are recorded in the architecture and demo documents.
