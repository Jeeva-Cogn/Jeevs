"""The production-certification suite.

Runs every certification area and aggregates the results into a single
machine-readable document. This is the structural half of the v1.0 release
gate: it proves the architecture, compatibility, and deployment guarantees
statically, without a network or an API key. Runtime guarantees (performance,
resilience, security) are certified by their own suites and folded into the
release package by :mod:`jeevs.certification.release`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from jeevs import __version__
from jeevs.certification.architecture import certify_architecture
from jeevs.certification.compatibility import certify_compatibility
from jeevs.certification.deployment import certify_deployment
from jeevs.certification.reports import CertificationReport, Status, worst
from jeevs.certification.security import certify_security

# Each entry is a named report producer. Keeping them as callables lets a
# caller run a subset (e.g. only the fast static checks).
CERTIFIERS: dict[str, Callable[[], CertificationReport]] = {
    "architecture": certify_architecture,
    "compatibility": certify_compatibility,
    "deployment": certify_deployment,
    "security": certify_security,
}


@dataclass(frozen=True, slots=True)
class SuiteResult:
    version: str
    reports: tuple[CertificationReport, ...]
    generated_at: str

    @property
    def status(self) -> Status:
        return worst([r.status for r in self.reports])

    @property
    def passed(self) -> bool:
        return self.status is not Status.FAIL

    def reports_by_name(self, name: str) -> dict[str, Any]:
        """The named report as a dict, or an empty dict if not run."""
        for report in self.reports:
            if report.name == name:
                return report.as_dict()
        return {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "suite": "production-certification",
            "version": self.version,
            "status": self.status.value,
            "generated_at": self.generated_at,
            "reports": {r.name: r.as_dict() for r in self.reports},
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)


def run_certification(
    selected: list[str] | None = None,
) -> SuiteResult:
    names = selected or list(CERTIFIERS)
    reports = [CERTIFIERS[name]() for name in names if name in CERTIFIERS]
    return SuiteResult(
        version=__version__,
        reports=tuple(reports),
        generated_at=datetime.now(UTC).isoformat(),
    )
