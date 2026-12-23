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
        self.root = root.resolve()
        self.run_id = run_id or self._new_run_id()
        if not re.fullmatch(r"RUN-[A-Za-z0-9-]+", self.run_id):
            raise ValueError(f"invalid run id: {self.run_id!r}")
        runs_root = self.validated_runs_root(self.root)
        self.path = runs_root / self.run_id
        self.path.mkdir(parents=True, exist_ok=False)
        self._event_sequence = 0
        self._inference_sequence = 0

    @classmethod
    def open(cls, root: Path, run_id: str) -> "RunStore":
        """Open an existing run without creating or mutating any artifact."""
        if not re.fullmatch(r"RUN-[A-Za-z0-9-]+", run_id):
            raise ValueError(f"invalid run id: {run_id!r}")
        instance = cls.__new__(cls)
        instance.root = root.resolve()
        instance.run_id = run_id
        runs_root = instance.validated_runs_root(instance.root)
        instance.path = runs_root / run_id
        if instance.path.is_symlink() or not instance.path.resolve().is_relative_to(runs_root):
            raise ValueError(f"run directory escapes the run root: {run_id!r}")
        if not instance.path.is_dir():
            raise FileNotFoundError(f"swarm run not found: {run_id}")
        instance._event_sequence = instance._last_event_sequence()
        instance._inference_sequence = instance._last_inference_sequence()
        return instance

    @staticmethod
    def validated_runs_root(root: Path) -> Path:
        root = root.resolve()
        candidate = root / ".clubs" / "swarm" / "runs"
        is_junction = getattr(candidate, "is_junction", lambda: False)()
        if candidate.is_symlink() or is_junction:
            raise ValueError("swarm runs root must not be a symlink or junction")
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError("swarm runs root escapes the repository")
        return candidate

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

    def _last_event_sequence(self) -> int:
        events_path = self.path / "events.jsonl"
        if not events_path.is_file():
            return 0
        last = 0
        for line_number, line in enumerate(events_path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
                sequence = event["sequence"]
            except (json.JSONDecodeError, KeyError, TypeError) as error:
                raise ValueError(f"invalid event at line {line_number} in run {self.run_id}") from error
            if not isinstance(sequence, int) or sequence != last + 1:
                raise ValueError(
                    f"non-contiguous event sequence at line {line_number} in run {self.run_id}: "
                    f"expected {last + 1}, got {sequence!r}"
                )
            last = sequence
        return last

    def _last_inference_sequence(self) -> int:
        inference_dir = self.path / "inference"
        if not inference_dir.is_dir():
            return 0
        sequences = []
        for path in inference_dir.glob("*.json"):
            prefix = path.name.split("-", 1)[0]
            if prefix.isdigit():
                sequences.append(int(prefix))
        return max(sequences, default=0)

    def write_json(self, relative_path: str, value: object) -> Path:
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        return self._atomic_text(relative_path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")

    def read_json(self, relative_path: str) -> object:
        path = self._destination(relative_path)
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise
        except json.JSONDecodeError as error:
            raise ValueError(f"invalid JSON artifact in run {self.run_id}: {relative_path}") from error

    def read_jsonl(self, relative_path: str) -> list[dict]:
        path = self._destination(relative_path)
        if not path.is_file():
            return []
        records = []
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"invalid JSONL artifact in run {self.run_id}: {relative_path}:{line_number}"
                ) from error
            if not isinstance(value, dict):
                raise ValueError(
                    f"non-object JSONL artifact in run {self.run_id}: {relative_path}:{line_number}"
                )
            records.append(value)
        return records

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

    def prepare_archive(self, task_id: str) -> list[tuple[Path, Path]]:
        """Plan moving a task's result/evaluation to tasks/<id>/superseded/NNN-*.

        One batch number (highest existing number + 1, across both file kinds) is used for the whole batch, so
        numbering gaps or a half-finished earlier batch can never make a destination collide with kept evidence.
        The caller holds the run lock, so check-then-move is safe.
        """
        task_dir = self._destination(f"tasks/{task_id}")
        archive = task_dir / "superseded"
        existing = [
            int(path.name.split("-", 1)[0]) for path in archive.glob("*-*.json")
            if path.name.split("-", 1)[0].isdigit()
        ] if archive.is_dir() else []
        number = max(existing, default=0) + 1
        moves = []
        for name in ("result.json", "evaluation.json"):
            source = task_dir / name
            if source.is_file():
                destination = archive / f"{number:03d}-{name}"
                if destination.exists():  # cannot happen under the lock; never overwrite evidence regardless
                    raise ValueError(f"refusing to overwrite archived evidence: {destination}")
                moves.append((source, destination))
        return moves

    def apply_archive(self, moves: list[tuple[Path, Path]]) -> None:
        for source, destination in moves:
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)

    def archive_task_artifacts(self, task_id: str) -> list[str]:
        moves = self.prepare_archive(task_id)
        self.apply_archive(moves)
        return [f"superseded/{destination.name}" for _, destination in moves]

    def update_manifest(self, manifest: RunManifest, **changes: object) -> RunManifest:
        updated = manifest.model_copy(update={**changes, "updated_at": now_iso()})
        self.write_json("manifest.json", updated)
        return updated

    def emit(self, event_type: str, **payload: object) -> None:
        self._event_sequence += 1
        event = {
            "schema_version": 1,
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
                    "schema_version": 1,
                    "sequence": self._event_sequence,
                    "type": "event.forwarding_failed",
                    "timestamp": now_iso(),
                    "run_id": self.run_id,
                    "source_event_sequence": event["sequence"],
                    "reason": str(error)[:2000],
                },
            )

    @property
    def inference_count(self) -> int:
        return self._inference_sequence

    def record_inference(
        self, purpose: str, prompt: str, response: str, duration_seconds: float | None = None,
    ) -> None:
        self._inference_sequence += 1
        record: dict[str, object] = {
            "purpose": purpose, "prompt": prompt, "response": response, "recorded_at": now_iso(),
        }
        if duration_seconds is not None:
            record.update(
                duration_seconds=round(duration_seconds, 3),
                prompt_chars=len(prompt), response_chars=len(response),
            )
        self.write_json(f"inference/{self._inference_sequence:03d}-{purpose}.json", record)
