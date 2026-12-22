from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from clubs.swarm import SwarmEngine, SwarmPolicy
from clubs.swarm.inference import InferenceRouter, ResourceManager
from clubs.swarm.repository import RunArtifactError, RunRepository
from clubs.swarm.storage import RunStore
from test_swarm_engine import ACCEPTED, PLAN, FakeBackend


def _completed_run(tmp_path: Path):
    backend = FakeBackend([PLAN, "Initial", ACCEPTED, "Refined", ACCEPTED, "Final"])
    engine = SwarmEngine(
        tmp_path,
        InferenceRouter(backend=backend, resources=ResourceManager(max_concurrent_inferences=1)),
        policy=SwarmPolicy(max_plan_retries=0),
    )
    return engine.run("Analyze architecture")


def test_repository_lists_and_loads_validated_run(tmp_path: Path) -> None:
    result = _completed_run(tmp_path)
    repository = RunRepository(tmp_path)

    summaries = repository.list_runs()

    assert [summary.run_id for summary in summaries] == [result.run_id]
    assert summaries[0].status == "completed"
    assert repository.load_manifest(result.run_id).schema_version == 1
    assert len(repository.load_plan(result.run_id).tasks) == 2
    events = repository.load_events(result.run_id)
    assert events[-1]["type"] == "run.completed"
    assert all(event["schema_version"] == 1 for event in events)


def test_v20_manifest_and_events_without_schema_version_remain_readable(tmp_path: Path) -> None:
    result = _completed_run(tmp_path)
    run_dir = Path(result.run_directory)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest.pop("schema_version")
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    for event in events:
        event.pop("schema_version", None)
    (run_dir / "events.jsonl").write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")

    repository = RunRepository(tmp_path)

    assert repository.load_manifest(result.run_id).schema_version == 1
    assert len(repository.load_events(result.run_id)) == len(events)


def test_repository_rejects_non_contiguous_event_sequence(tmp_path: Path) -> None:
    result = _completed_run(tmp_path)
    events_path = Path(result.run_directory) / "events.jsonl"
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    events[-1]["sequence"] += 1
    events_path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")

    with pytest.raises(RunArtifactError, match="event sequence"):
        RunRepository(tmp_path).load_events(result.run_id)


def test_repository_rejects_manifest_directory_mismatch(tmp_path: Path) -> None:
    result = _completed_run(tmp_path)
    manifest_path = Path(result.run_directory) / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["run_id"] = "RUN-other"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(RunArtifactError, match="does not match directory"):
        RunRepository(tmp_path).load_manifest(result.run_id)


def test_repository_rejects_future_manifest_and_event_schema_versions(tmp_path: Path) -> None:
    result = _completed_run(tmp_path)
    run_dir = Path(result.run_directory)
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["schema_version"] = 999
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(RunArtifactError, match="invalid manifest"):
        RunRepository(tmp_path).load_manifest(result.run_id)

    manifest["schema_version"] = 1
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    events_path = run_dir / "events.jsonl"
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines()]
    events[0]["schema_version"] = 999
    events_path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")
    with pytest.raises(RunArtifactError, match="unsupported event schema version"):
        RunRepository(tmp_path).load_events(result.run_id)


def test_run_store_rejects_symlinked_runs_root(tmp_path: Path) -> None:
    club_root = tmp_path / "club"
    external = tmp_path / "external"
    runs_path = club_root / ".clubs/swarm/runs"
    runs_path.parent.mkdir(parents=True)
    external.mkdir()
    try:
        os.symlink(external, runs_path, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"directory symlinks unavailable: {error}")

    with pytest.raises(ValueError, match="symlink or junction"):
        RunStore(club_root)
    with pytest.raises(ValueError, match="symlink or junction"):
        RunStore.open(club_root, "RUN-safe")
    with pytest.raises(RunArtifactError, match="symlink or junction"):
        RunRepository(club_root).list_runs()
