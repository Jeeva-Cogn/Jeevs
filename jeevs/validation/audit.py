"""Platform audit — Prime inspects Jeevs using Jeevs's own tooling.

This is not a new subsystem: it aggregates the *existing* certification,
resilience, and availability probes into one honest, categorized snapshot so an
operator (or Prime) can see the real state of the platform at a glance. Every
line is measured by calling the real tooling — nothing is asserted. Each area
is categorized as ``completed``, ``experimental``, ``requires_infrastructure``,
``requires_credentials``, or carries ``technical_debt`` / ``operational_risk``
notes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class AuditArea:
    area: str
    category: str                  # completed | requires_credentials | ...
    detail: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"area": self.area, "category": self.category,
                "detail": self.detail, "evidence": self.evidence}


@dataclass(frozen=True, slots=True)
class AuditReport:
    version: str
    generated_at: str
    areas: tuple[AuditArea, ...]

    def by_category(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for a in self.areas:
            out.setdefault(a.category, []).append(a.area)
        return out

    def as_dict(self) -> dict[str, Any]:
        return {"version": self.version, "generated_at": self.generated_at,
                "by_category": self.by_category(),
                "areas": [a.as_dict() for a in self.areas]}

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)


def _certification_area() -> AuditArea:
    from jeevs.certification import run_certification
    result = run_certification()
    return AuditArea(
        "certification",
        "completed" if result.passed else "operational_risk",
        f"production certification {result.status.value}",
        evidence={r.name: r.status.value for r in result.reports})


def _resilience_area() -> AuditArea:
    from jeevs.resilience import run_chaos
    report = run_chaos()
    return AuditArea(
        "resilience", "completed" if report.passed else "operational_risk",
        f"{sum(1 for o in report.outcomes if o.recovered)}/"
        f"{len(report.outcomes)} chaos scenarios recover",
        evidence=report.as_dict()["modes"])


def _availability_area(name: str, probe: Any, key: str) -> AuditArea:
    items = probe()
    # Status objects expose `installed` (voice/backends) or `configured`
    # (integrations); both mean "usable here".
    available = [i.name for i in items
                 if getattr(i, "installed", getattr(i, "configured", False))]
    total = len(items)
    return AuditArea(
        name,
        "completed" if available else "requires_credentials",
        f"{len(available)}/{total} {key} available/configured here",
        evidence={"available": available, "total": total})


def _importable_area(name: str, module: str, attr: str) -> AuditArea:
    import importlib
    try:
        mod = importlib.import_module(module)
        ok = hasattr(mod, attr)
        return AuditArea(name, "completed" if ok else "operational_risk",
                         f"{module}.{attr} importable")
    except Exception as exc:  # noqa: BLE001
        return AuditArea(name, "operational_risk", f"import failed: {exc}")


def _model_backend_area() -> AuditArea:
    import os
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    return AuditArea(
        "model_backend",
        "completed" if has_key else "requires_credentials",
        ("ANTHROPIC_API_KEY present — generation available" if has_key else
         "no ANTHROPIC_API_KEY — Prime plans/delegates but cannot generate"),
        evidence={"anthropic_api_key": has_key})


def run_platform_audit() -> AuditReport:
    """Aggregate the real probes into one honest audit snapshot.

    Synchronous tooling — it composes the certification suite, which wraps
    ``asyncio.run`` internally, so call it from a sync context (the CLI), not
    from inside a running event loop."""
    from jeevs import __version__
    from jeevs.enterprise import available_backends
    from jeevs.integrations import available_integrations
    from jeevs.interface import available_engines

    areas = [
        _importable_area("architecture", "jeevs", "SUBSYSTEM_BOOT_ORDER"),
        _certification_area(),
        _resilience_area(),
        _model_backend_area(),
        _availability_area("voice_engines", available_engines, "voice engines"),
        _availability_area("integrations", available_integrations, "integrations"),
        _availability_area("secret_backends", available_backends,
                           "secret managers"),
        _importable_area("api", "jeevs.api", "create_app"),
        _importable_area("cli", "jeevs.cli", "main"),
        _importable_area("sdk", "jeevs.sdk", "JeevsClient"),
        _importable_area("contextpack", "jeevs.contextpack", "pack_repository"),
        _importable_area("memory", "jeevs.memory", "MemoryStore"),
        _importable_area("knowledge", "jeevs.knowledge", "KnowledgeIndex"),
        _importable_area("benchmarks", "jeevs.benchmarks", "run_benchmarks"),
        _importable_area("validation", "jeevs.validation", "run_delivery"),
        _importable_area("enterprise", "jeevs.enterprise", "TenancyRegistry"),
    ]
    return AuditReport(version=__version__,
                       generated_at=datetime.now(UTC).isoformat(),
                       areas=tuple(areas))
