"""Real-world validation — Prime proves itself on real project specs.

Runs project specifications through Prime and records **honest** outcomes:
what actually happened, measured metrics where a model backend is present, and
explicit "not measurable" where it is not — never a fabricated delivery or an
invented score. Benchmark history tracks trends across deliveries, and the
improvement reports are advisory only (operator approval is mandatory; Jeevs is
never auto-modified).

    python -m jeevs.validation --level 1
"""

from jeevs.validation.audit import (
    AuditArea,
    AuditReport,
    run_platform_audit,
)
from jeevs.validation.harness import (
    QUALITATIVE_METRICS,
    DeliveryRecord,
    run_delivery,
)
from jeevs.validation.history import BenchmarkHistory
from jeevs.validation.improvement import (
    REPORT_KINDS,
    ImprovementReport,
    generate_reports,
)
from jeevs.validation.specs import (
    ALL_SPECS,
    LEVEL_1,
    LEVEL_2,
    LEVEL_3,
    OPERATOR_PROJECTS,
    ProjectSpec,
    spec_by_name,
    specs_for_level,
)

__all__ = [
    "ALL_SPECS",
    "AuditArea",
    "AuditReport",
    "BenchmarkHistory",
    "DeliveryRecord",
    "ImprovementReport",
    "LEVEL_1",
    "LEVEL_2",
    "LEVEL_3",
    "OPERATOR_PROJECTS",
    "QUALITATIVE_METRICS",
    "REPORT_KINDS",
    "ProjectSpec",
    "generate_reports",
    "run_delivery",
    "run_platform_audit",
    "spec_by_name",
    "specs_for_level",
]
