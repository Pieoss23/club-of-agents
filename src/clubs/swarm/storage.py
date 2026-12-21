"""Filesystem persistence for inspectable and recoverable swarm runs."""

from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path

from clubs import messaging
from clubs.swarm.models import RunManifest, now_iso


class RunStore:
    def __init__(self, root: Path, run_id: str | None = None) -> None:
        self.root = root
        self.run_id = run_id or self._new_run_id()
        if not re.fullmatch(r"RUN-[A-Za-z0-9-]+", self.run_id):
            raise ValueError(f"invalid run id: {self.run_id!r}")
        self.path = root / ".clubs" / "swarm" / "runs" / self.run_id
        self.path.mkdir(parents=True, exist_ok=False)
        self._event_sequence = 0
        self._inference_sequence = 0

    @staticmethod
    def _new_run_id() -> str:
        stamp = now_iso().replace("-", "").replace(":", "").replace("+00:00", "Z").split(".")[0]
        return f"RUN-{stamp}-{uuid.uuid4().hex[:8]}"

    def _atomic_text(self, relative_path: str, text: str) -> Path:
        destination = self._destination(relative_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, destination)
        return destination

    def _destination(self, relative_path: str) -> Path:
        relative = Path(relative_path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"run artifact path escapes the run directory: {relative_path!r}")
        destination = (self.path / relative).resolve()
        if not destination.is_relative_to(self.path.resolve()):
            raise ValueError(f"run artifact path escapes the run directory: {relative_path!r}")
        return destination

    def write_json(self, relative_path: str, value: object) -> Path:
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        return self._atomic_text(relative_path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")

    def write_text(self, relative_path: str, value: str) -> Path:
        return self._atomic_text(relative_path, value)

    def append_jsonl(self, relative_path: str, value: object) -> Path:
        destination = self._destination(relative_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        with destination.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(value, ensure_ascii=False) + "\n")
        return destination

    def update_manifest(self, manifest: RunManifest, **changes: object) -> RunManifest:
        updated = manifest.model_copy(update={**changes, "updated_at": now_iso()})
        self.write_json("manifest.json", updated)
        return updated

    def emit(self, event_type: str, **payload: object) -> None:
        self._event_sequence += 1
        event = {
            "sequence": self._event_sequence,
            "type": event_type,
            "timestamp": now_iso(),
            "run_id": self.run_id,
            **payload,
        }
        self.append_jsonl("events.jsonl", event)
        try:
            messaging.emit_event(
                self.root, f"swarm.{event_type}", run_id=self.run_id,
                sequence=self._event_sequence, **payload,
            )
        except Exception as error:
            self._event_sequence += 1
            self.append_jsonl(
                "events.jsonl",
                {
                    "sequence": self._event_sequence,
                    "type": "event.forwarding_failed",
                    "timestamp": now_iso(),
                    "run_id": self.run_id,
                    "source_event_sequence": event["sequence"],
                    "reason": str(error)[:2000],
                },
            )

    def record_inference(self, purpose: str, prompt: str, response: str) -> None:
        self._inference_sequence += 1
        self.write_json(
            f"inference/{self._inference_sequence:03d}-{purpose}.json",
            {"purpose": purpose, "prompt": prompt, "response": response, "recorded_at": now_iso()},
        )
