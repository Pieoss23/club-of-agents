"""Read-only provider diagnostics for the Ollama/OpenAI-compatible endpoint.

Performs one GET on ``<base_url>/models``. It never sends a prompt, never loads a model, and never
writes anything, so it is safe to run before every swarm run or resume.
"""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

MAX_BODY_BYTES = 1_000_000
MAX_LISTED_MODELS = 20


@dataclass(frozen=True)
class HealthCheck:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class HealthReport:
    base_url: str
    model: str
    checks: list[HealthCheck] = field(default_factory=list)
    latency_ms: int | None = None
    available_models: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(check.ok for check in self.checks)

    @property
    def first_failure(self) -> HealthCheck | None:
        return next((check for check in self.checks if not check.ok), None)


def _model_matches(requested: str, installed: str) -> bool:
    if requested == installed:
        return True
    # Ollama treats an untagged name as :latest.
    return ":" not in requested and installed == f"{requested}:latest"


def _display(url: str) -> str:
    """The URL without any user:password@ part, safe to print."""
    parsed = urllib.parse.urlparse(url)
    if "@" not in parsed.netloc:
        return url
    return urllib.parse.urlunparse(parsed._replace(netloc=parsed.netloc.rsplit("@", 1)[1]))


def check_provider(
    base_url: str, model: str, *, timeout: float = 5.0,
    fetch: Callable[..., object] = urllib.request.urlopen,
) -> HealthReport:
    base = base_url.rstrip("/")
    shown = _display(base)
    checks: list[HealthCheck] = []

    def report(latency: int | None = None, models: list[str] | None = None) -> HealthReport:
        return HealthReport(shown, model, checks, latency, (models or [])[:MAX_LISTED_MODELS])

    parsed = urllib.parse.urlparse(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        checks.append(HealthCheck("endpoint", False, "base URL must be an http(s) URL"))
        return report()

    request = urllib.request.Request(f"{base}/models", headers={"Accept": "application/json"})
    began = time.monotonic()
    try:
        with fetch(request, timeout=timeout) as response:  # type: ignore[operator]
            raw = response.read(MAX_BODY_BYTES + 1)
    except urllib.error.HTTPError as error:
        checks.append(HealthCheck("endpoint", False, f"HTTP {error.code} from {shown}/models"))
        return report()
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as error:
        reason = getattr(error, "reason", error)
        checks.append(HealthCheck(
            "endpoint", False, f"cannot reach {shown} ({reason}); is `ollama serve` running?",
        ))
        return report()
    latency = int((time.monotonic() - began) * 1000)
    checks.append(HealthCheck("endpoint", True, f"reachable in {latency} ms"))

    if len(raw) > MAX_BODY_BYTES:
        checks.append(HealthCheck("model-list", False, "model list response is unreasonably large"))
        return report(latency)
    try:
        payload = json.loads(raw)
        models = [str(item["id"]) for item in payload["data"]]
    except (ValueError, KeyError, TypeError):
        checks.append(HealthCheck(
            "model-list", False, "unexpected /models response; not an OpenAI-compatible endpoint?",
        ))
        return report(latency)
    checks.append(HealthCheck("model-list", True, f"{len(models)} model(s) installed"))

    if any(_model_matches(model, installed) for installed in models):
        checks.append(HealthCheck("model", True, f"{model} is installed"))
    else:
        checks.append(HealthCheck("model", False, f"{model} is not installed; run `ollama pull {model}`"))
    return report(latency, models)
