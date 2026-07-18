"""Machine-readable certification results.

A certification is a set of independent *checks*, each producing a
:class:`CheckResult` with a status (``pass`` / ``warn`` / ``fail``), a
human-readable message, and structured evidence. Results roll up into a
:class:`CertificationReport` whose overall status is the worst of its checks.
Everything serializes to plain JSON so reports are diffable, archivable, and
consumable by CI — no claim without evidence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class Status(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"

    @property
    def rank(self) -> int:
        return {"pass": 0, "warn": 1, "fail": 2}[self.value]


def worst(statuses: list[Status]) -> Status:
    """The most severe status in a set (``pass`` for an empty set)."""
    return max(statuses, key=lambda s: s.rank, default=Status.PASS)


@dataclass(frozen=True, slots=True)
class CheckResult:
    check: str
    status: Status
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "status": self.status.value,
            "message": self.message,
            "evidence": self.evidence,
        }

    @property
    def ok(self) -> bool:
        return self.status is not Status.FAIL


@dataclass(frozen=True, slots=True)
class CertificationReport:
    name: str
    results: tuple[CheckResult, ...]
    generated_at: str = ""

    @classmethod
    def of(cls, name: str, results: list[CheckResult]) -> CertificationReport:
        return cls(name=name, results=tuple(results),
                   generated_at=datetime.now(UTC).isoformat())

    @property
    def status(self) -> Status:
        return worst([r.status for r in self.results])

    @property
    def passed(self) -> bool:
        """True unless some check failed (warnings do not fail a report)."""
        return self.status is not Status.FAIL

    def counts(self) -> dict[str, int]:
        out = {s.value: 0 for s in Status}
        for r in self.results:
            out[r.status.value] += 1
        return out

    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if r.status is Status.FAIL]

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "generated_at": self.generated_at,
            "counts": self.counts(),
            "results": [r.as_dict() for r in self.results],
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)


def _p(check: str, message: str, **evidence: Any) -> CheckResult:
    return CheckResult(check, Status.PASS, message, evidence)


def _w(check: str, message: str, **evidence: Any) -> CheckResult:
    return CheckResult(check, Status.WARN, message, evidence)


def _f(check: str, message: str, **evidence: Any) -> CheckResult:
    return CheckResult(check, Status.FAIL, message, evidence)
