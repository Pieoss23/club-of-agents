# FEATURE-032 — provider diagnostics and preflight

`clubs.swarm.health.check_provider(base_url, model, timeout, fetch)` returns a `HealthReport` of ordered
checks: `endpoint` (reachable, latency), `model-list` (valid OpenAI-compatible payload), `model` (installed).
It stops at the first structural failure, never sends a prompt, and is bounded: 5 s default timeout, 1 MB
response cap, at most 20 model names echoed, `http`/`https` schemes only (urllib would otherwise accept
`file:`).

Surfaces: `club swarm doctor`, and a preflight in `swarm run` / `swarm resume` that exits 1 before any run
directory is created or touched. `--skip-preflight` is the escape hatch for proxies that do not expose `/models`.

Credentials in the URL (`user:pass@host`) are stripped from every printed message; `http.client` protocol errors
fail the check instead of raising. Redirects are still followed by urllib's default opener.

Limits: confirms presence, not that the model fits in VRAM or can follow the schema; a healthy check does not
guarantee the later inference succeeds (the engine's timeouts, budgets, and resume still apply). Only the Ollama
provider is supported by the CLI. A cloud endpoint needing an API key is not supported by this check.

Rollback: remove `health.py`, the `doctor` command, `_preflight` calls, and `--skip-preflight`.
