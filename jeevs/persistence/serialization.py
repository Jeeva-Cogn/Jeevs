"""Canonical JSON serialization for the OS's persisted objects.

Two object families cross the durability boundary: memory records and
workflow runs. Both are encoded to plain JSON documents with explicit,
versioned shapes (``"format"`` field) so a store written today is readable
after the schema evolves.

Fidelity contract, stated rather than assumed:

- :class:`MemoryRecord` round-trips exactly — every field, including enum
  kind and timezone-aware timestamps.
- :class:`WorkflowRun` round-trips its orchestration state exactly — spec,
  step statuses, attempts, failure reasons, timestamps, correlation id.
  Step *outputs* are data produced by executors; they are preserved as JSON
  values (datetimes tagged and restored, enums stored as their values,
  dataclasses flattened to dicts, tuples as lists). An output value that
  cannot be represented as data raises :class:`SerializationError` naming
  the offending path at *save* time — a run that cannot be recovered must
  fail loudly when saved, not silently when recovered.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime
from enum import Enum
from typing import Any

from jeevs.memory import MemoryKind, MemoryRecord
from jeevs.routing import TaskClass
from jeevs.workflow import (
    RunStatus,
    StepSpec,
    StepState,
    StepStatus,
    WorkflowRun,
    WorkflowSpec,
)

MEMORY_FORMAT = 1
RUN_FORMAT = 1

_DATETIME_TAG = "$datetime"


class SerializationError(ValueError):
    """The object cannot be represented as durable data."""


# -- data values (step outputs) ---------------------------------------------

def encode_value(value: Any, path: str = "$") -> Any:
    """Encode one output value to JSON-compatible data, or fail naming the

    path so the producing executor can be fixed."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return {_DATETIME_TAG: value.isoformat()}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [encode_value(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise SerializationError(f"non-string key {k!r} at {path}")
            out[k] = encode_value(v, f"{path}.{k}")
        return out
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return encode_value(dataclasses.asdict(value), path)
    raise SerializationError(
        f"unserializable {type(value).__name__} at {path}: {value!r:.120}"
    )


def decode_value(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {_DATETIME_TAG}:
            return datetime.fromisoformat(value[_DATETIME_TAG])
        return {k: decode_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decode_value(v) for v in value]
    return value


# -- memory records -----------------------------------------------------------

def encode_memory_record(record: MemoryRecord) -> dict[str, Any]:
    return {
        "format": MEMORY_FORMAT,
        "record_id": record.record_id,
        "kind": record.kind.value,
        "subject": record.subject,
        "content": record.content,
        "source": record.source,
        "confidence": record.confidence,
        "tags": list(record.tags),
        "supersedes": record.supersedes,
        "created_at": record.created_at.isoformat(),
    }


def decode_memory_record(data: dict[str, Any]) -> MemoryRecord:
    if data.get("format") != MEMORY_FORMAT:
        raise SerializationError(f"unknown memory record format {data.get('format')!r}")
    return MemoryRecord(
        kind=MemoryKind(data["kind"]),
        subject=data["subject"],
        content=data["content"],
        source=data["source"],
        confidence=data["confidence"],
        tags=tuple(data["tags"]),
        supersedes=data["supersedes"],
        record_id=data["record_id"],
        created_at=datetime.fromisoformat(data["created_at"]),
    )


# -- workflow runs -------------------------------------------------------------

def _encode_step_spec(spec: StepSpec) -> dict[str, Any]:
    return {
        "step_id": spec.step_id,
        "description": spec.description,
        "task_class": spec.task_class.value,
        "depends_on": list(spec.depends_on),
        "gate": spec.gate,
        "token_budget": spec.token_budget,
        "max_retries": spec.max_retries,
        "optional": spec.optional,
    }


def _decode_step_spec(data: dict[str, Any]) -> StepSpec:
    return StepSpec(
        step_id=data["step_id"],
        description=data["description"],
        task_class=TaskClass(data["task_class"]),
        depends_on=tuple(data["depends_on"]),
        gate=data["gate"],
        token_budget=data["token_budget"],
        max_retries=data["max_retries"],
        optional=data["optional"],
    )


def encode_run(run: WorkflowRun) -> dict[str, Any]:
    return {
        "format": RUN_FORMAT,
        "run_id": run.run_id,
        "status": run.status.value,
        "correlation_id": run.correlation_id,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "spec": {
            "name": run.spec.name,
            "description": run.spec.description,
            "steps": [_encode_step_spec(s) for s in run.spec.steps],
        },
        "steps": {
            step_id: {
                "status": state.status.value,
                "attempts": state.attempts,
                "failure_reason": state.failure_reason,
                "output": encode_value(
                    state.output, f"$.steps.{step_id}.output"
                ),
            }
            for step_id, state in run.steps.items()
        },
    }


def decode_run(data: dict[str, Any]) -> WorkflowRun:
    if data.get("format") != RUN_FORMAT:
        raise SerializationError(f"unknown run format {data.get('format')!r}")
    spec = WorkflowSpec(
        name=data["spec"]["name"],
        description=data["spec"]["description"],
        steps=tuple(_decode_step_spec(s) for s in data["spec"]["steps"]),
    )
    specs = {s.step_id: s for s in spec.steps}
    steps = {
        step_id: StepState(
            spec=specs[step_id],
            status=StepStatus(entry["status"]),
            attempts=entry["attempts"],
            output=decode_value(entry["output"]),
            failure_reason=entry["failure_reason"],
        )
        for step_id, entry in data["steps"].items()
    }
    started = data["started_at"]
    finished = data["finished_at"]
    return WorkflowRun(
        spec=spec,
        run_id=data["run_id"],
        status=RunStatus(data["status"]),
        steps=steps,
        started_at=datetime.fromisoformat(started) if started else None,
        finished_at=datetime.fromisoformat(finished) if finished else None,
        correlation_id=data["correlation_id"],
    )
