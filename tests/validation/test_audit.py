"""The platform audit aggregates real probes into an honest categorization.

Prime using Jeevs to inspect Jeevs: every area is measured by the real tooling,
and environment facts (no credentials) are categorized honestly as
``requires_credentials`` — never as a failure.
"""

from __future__ import annotations

import json

from jeevs.validation import OPERATOR_PROJECTS, run_platform_audit
from jeevs.validation.audit import run_platform_audit as _direct


def test_audit_covers_the_core_areas() -> None:
    report = run_platform_audit()
    areas = {a.area for a in report.areas}
    assert {
        "architecture", "certification", "resilience", "model_backend",
        "voice_engines", "integrations", "secret_backends", "api", "cli",
        "sdk", "contextpack", "memory", "knowledge", "benchmarks",
        "validation", "enterprise",
    } <= areas


def test_certification_and_resilience_are_completed() -> None:
    report = run_platform_audit()
    by_area = {a.area: a for a in report.areas}
    assert by_area["certification"].category == "completed"
    assert by_area["resilience"].category == "completed"
    assert "6/6" in by_area["resilience"].detail


def test_missing_credentials_are_honest_not_failures() -> None:
    report = run_platform_audit()
    by_area = {a.area: a for a in report.areas}
    # No model key / no cloud SDKs here → requires_credentials, not a risk.
    assert by_area["model_backend"].category == "requires_credentials"
    assert by_area["integrations"].category == "requires_credentials"
    assert by_area["secret_backends"].category == "requires_credentials"


def test_no_area_is_importable_and_broken() -> None:
    report = run_platform_audit()
    # Every code area should import cleanly; an operational_risk here would be a
    # real regression, so the audit must report none on a healthy tree.
    risks = report.by_category().get("operational_risk", [])
    assert risks == []


def test_audit_report_serializes() -> None:
    report = run_platform_audit()
    doc = json.loads(report.to_json())
    assert doc["version"]
    assert doc["by_category"]
    assert len(doc["areas"]) == len(report.areas)


def test_direct_and_exported_audit_agree() -> None:
    assert {a.area for a in _direct().areas} == {
        a.area for a in run_platform_audit().areas}


def test_operator_projects_are_registered() -> None:
    names = {s.name for s in OPERATOR_PROJECTS}
    assert len(OPERATOR_PROJECTS) == 10
    assert {"expense-tracker", "careeros", "credit-society", "job-portal",
            "personal-portfolio"} <= names
    for spec in OPERATOR_PROJECTS:
        assert spec.requirements and spec.success_criteria
