"""Production certification — verifiable guarantees for the v1.0 release.

Jeevs's architecture is complete; certification proves it. This package runs
independent, evidence-producing *checks* over the real system and rolls them
into machine-readable :class:`CertificationReport` documents. Nothing here
fabricates a result: every check imports, parses, or exercises the actual
code and records what it found.

- :mod:`.architecture` — boot-manifest consistency, importability, frozen
  layering, and an acyclic import graph.
- :mod:`.compatibility` — public API surface (no removals vs. a committed
  baseline), configuration, plugin, and provider compatibility.
- :mod:`.deployment` — the shipped deployment artifacts parse and stay
  consistent with the API surface.
- :mod:`.suite` — the aggregate production-certification run.

Runtime certifications — performance, resilience, and security — live in the
benchmark laboratory and the security/chaos test suites, and are folded into
the final release package.
"""

from jeevs.certification.architecture import certify_architecture
from jeevs.certification.compatibility import (
    certify_compatibility,
    public_surface,
    write_baseline,
)
from jeevs.certification.deployment import certify_deployment
from jeevs.certification.release import (
    ReleaseCandidate,
    assemble,
    render_summary,
    write_release_package,
)
from jeevs.certification.reports import (
    CertificationReport,
    CheckResult,
    Status,
    worst,
)
from jeevs.certification.security import certify_security
from jeevs.certification.suite import SuiteResult, run_certification

__all__ = [
    "CertificationReport",
    "CheckResult",
    "ReleaseCandidate",
    "Status",
    "SuiteResult",
    "assemble",
    "certify_architecture",
    "certify_compatibility",
    "certify_deployment",
    "certify_security",
    "public_surface",
    "render_summary",
    "run_certification",
    "worst",
    "write_baseline",
    "write_release_package",
]
