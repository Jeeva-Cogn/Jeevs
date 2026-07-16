"""Verification system — evidence-based claim checking.

The verification system exists because model output asserting success is not
evidence of success. Every claim a workflow makes ("tests pass", "the
endpoint returns 200", "the app builds") must be backed by :class:`Evidence`
captured from an actual observation — a command exit code, a captured HTTP
response, a build log — before the quality system will accept it.

Division of labor with the quality system: verification establishes *facts*
("pytest exited 0, 42 passed"); quality gates apply *judgment* over those
facts ("coverage below threshold — block"). Verification never blocks by
itself; it produces the evidence record that gates consume.

Verifiers are honest about their limits: a check that could not run reports
``INCONCLUSIVE``, never ``PASSED``. Under the default configuration
(``quality.require_verification_evidence``), an inconclusive check fails the
consuming gate — absence of evidence is treated as failure, not success.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol


class CheckOutcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"  # the check itself could not run


class EvidenceKind(StrEnum):
    COMMAND = "command"        # exit code + captured output of a real execution
    HTTP = "http"              # captured request/response pair
    FILE = "file"              # existence/content/hash of an artifact
    BUILD = "build"            # build tool result (gradle, flutter, docker)
    TEST_REPORT = "test_report"  # parsed structured test results


@dataclass(frozen=True, slots=True)
class Evidence:
    """One captured observation supporting or refuting a claim.

    ``summary`` must contain the load-bearing detail (exit code, status code,
    counts) so an auditor can judge the claim from the record alone;
    ``artifact_path`` points at the full capture under ``.jeevs/logs``.
    """

    kind: EvidenceKind
    summary: str
    artifact_path: str | None = None
    captured_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class Claim:
    """A statement a workflow step wants accepted as true."""

    statement: str               # e.g. "unit tests pass on the api package"
    step_id: str
    run_id: str
    claim_id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(frozen=True, slots=True)
class VerificationResult:
    claim: Claim
    outcome: CheckOutcome
    evidence: tuple[Evidence, ...]
    verifier: str
    detail: str = ""

    @property
    def is_backed(self) -> bool:
        """True only for a pass supported by at least one piece of evidence."""
        return self.outcome is CheckOutcome.PASSED and bool(self.evidence)


class Verifier(Protocol):
    """A component able to check one category of claim.

    Built-in verifiers planned for the reference set: command exit
    (``pytest``, ``ruff``, ``mypy``), HTTP probe (FastAPI endpoints), build
    (``flutter build``, ``gradle assemble``), and artifact existence. Plugins
    add more via the ``tools`` capability.
    """

    @property
    def name(self) -> str: ...

    def can_verify(self, claim: Claim) -> bool: ...

    async def verify(self, claim: Claim) -> VerificationResult: ...


class VerifierRegistry:
    """Dispatches claims to the first verifier that can handle them."""

    def __init__(self) -> None:
        self._verifiers: list[Verifier] = []

    def register(self, verifier: Verifier) -> None:
        self._verifiers.append(verifier)

    async def verify(self, claim: Claim) -> VerificationResult:
        for verifier in self._verifiers:
            if verifier.can_verify(claim):
                return await verifier.verify(claim)
        return VerificationResult(
            claim=claim,
            outcome=CheckOutcome.INCONCLUSIVE,
            evidence=(),
            verifier="none",
            detail="no registered verifier can check this claim",
        )
