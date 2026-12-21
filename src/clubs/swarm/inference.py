"""Inference boundary and resource governance for CoA 2.0."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Protocol

import urllib.request

from clubs.adapters.http_client import openai_compatible_complete


class InferenceBackend(Protocol):
    provider_name: str
    model: str

    def complete(self, prompt: str, *, timeout_seconds: int) -> str: ...


@dataclass(frozen=True)
class OllamaBackend:
    model: str = "qwen3:8b"
    base_url: str = "http://localhost:11434/v1"
    timeout: int = 600
    fetch: object = urllib.request.urlopen
    provider_name: str = "ollama"

    def complete(self, prompt: str, *, timeout_seconds: int) -> str:
        return openai_compatible_complete(
            self.base_url,
            api_key="ollama",
            model=self.model,
            prompt=prompt,
            timeout=min(self.timeout, timeout_seconds),
            fetch=self.fetch,  # type: ignore[arg-type]
        )


@dataclass
class ResourceManager:
    max_concurrent_inferences: int = 1
    _active: int = field(default=0, init=False)
    peak_active: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if self.max_concurrent_inferences < 1:
            raise ValueError("max_concurrent_inferences must be at least 1")
        self._semaphore = threading.BoundedSemaphore(self.max_concurrent_inferences)
        self._counter_lock = threading.Lock()

    def run(self, fn):
        with self._semaphore:
            with self._counter_lock:
                self._active += 1
                self.peak_active = max(self.peak_active, self._active)
            try:
                return fn()
            finally:
                with self._counter_lock:
                    self._active -= 1


@dataclass
class InferenceRouter:
    backend: InferenceBackend
    resources: ResourceManager

    @property
    def provider_name(self) -> str:
        return self.backend.provider_name

    @property
    def model(self) -> str:
        return self.backend.model

    def complete(self, prompt: str, *, timeout_seconds: int) -> str:
        return self.resources.run(lambda: self.backend.complete(prompt, timeout_seconds=timeout_seconds))
