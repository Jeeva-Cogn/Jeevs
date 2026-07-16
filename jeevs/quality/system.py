"""Quality system — gates that block substandard output.

A quality gate is a named bundle of criteria a deliverable must satisfy
before it leaves the OS: before a step counts as done (``StepSpec.gate``),
and before anything is handed to the user (the ``PRE_SUBMIT`` hook point).
Gates apply judgment over facts established by the verification system —
gates never gather their own evidence.

Severity semantics: each criterion has a severity; findings at or above the
configured ``blocking_severity`` fail the gate, lower severities are reported
but do not block. A blocked deliverable goes back to the producing step with
the full gate report — quality failures are actionable feedback, not dead
ends.

Criteria must be deterministic given the same verification results: two
evaluations of the same evidence must agree, or gate outcomes become noise.
Judgment-by-model (review-style criteria) is allowed but must be pinned to a
rubric and routed through the verification system so its output is itself
recorded evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Protocol

from jeevs.verification import VerificationResult


class Severity(IntEnum):
    INFO = 1      # observation; never blocks
    WARNING = 2   # should fix; blocks only if configured strictly
    ERROR = 3     # defect; blocks under the default configuration
    CRITICAL = 4  # unacceptable (security issue, data loss risk); always blocks


@dataclass(frozen=True, slots=True)
class Finding:
    """One criterion's judgment against the evidence."""

    criterion: str
    severity: Severity
    message: str
    location: str = ""       # file:line or artifact reference where applicable


class Criterion(Protocol):
    """One deterministic check inside a gate."""

    @property
    def name(self) -> str: ...

    def evaluate(self, results: list[VerificationResult]) -> list[Finding]: ...


@dataclass(frozen=True, slots=True)
class GateReport:
    gate: str
    passed: bool
    findings: tuple[Finding, ...]
    blocking_severity: Severity

    @property
    def blocking_findings(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity >= self.blocking_severity)


@dataclass(slots=True)
class QualityGate:
    """A named bundle of criteria applied to one kind of deliverable.

    Reference gates the OS ships with (see docs/subsystems/quality-system.md
    for their criteria): ``code-change`` (tests, lint, types, no unverified
    claims), ``api-endpoint`` (probe evidence, schema validity),
    ``mobile-build`` (build evidence for Android/Flutter targets), and
    ``document`` (structure and claim-evidence checks for written output).
    """

    name: str
    criteria: list[Criterion] = field(default_factory=list)

    def evaluate(
        self,
        results: list[VerificationResult],
        blocking_severity: Severity = Severity.ERROR,
    ) -> GateReport:
        findings: list[Finding] = []
        for criterion in self.criteria:
            findings.extend(criterion.evaluate(results))
        blocking = [f for f in findings if f.severity >= blocking_severity]
        return GateReport(
            gate=self.name,
            passed=not blocking,
            findings=tuple(findings),
            blocking_severity=blocking_severity,
        )


class GateRegistry:
    """Registry the workflow engine resolves ``StepSpec.gate`` names against."""

    def __init__(self) -> None:
        self._gates: dict[str, QualityGate] = {}

    def register(self, gate: QualityGate) -> None:
        if gate.name in self._gates:
            raise ValueError(f"gate {gate.name!r} already registered")
        self._gates[gate.name] = gate

    def get(self, name: str) -> QualityGate:
        try:
            return self._gates[name]
        except KeyError:
            raise KeyError(
                f"unknown quality gate {name!r}; a StepSpec referenced a gate "
                "that was never registered"
            ) from None
