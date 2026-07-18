"""The production-certification suite must pass on this repository.

These tests are the meta-guarantee: they run the real certification checks
against the actual codebase, so a regression that breaks an architectural
invariant, removes a public symbol, or corrupts a deployment artifact fails
CI here. They also prove each check *can* fail — a certifier that always
passes certifies nothing.
"""

from __future__ import annotations

import json

import pytest

from jeevs.certification import (
    CertificationReport,
    Status,
    certify_architecture,
    certify_compatibility,
    certify_deployment,
    public_surface,
    run_certification,
)
from jeevs.certification.architecture import (
    _imported_packages,
    check_acyclic_dependencies,
    check_frozen_layering,
)
from jeevs.certification.compatibility import check_api_compatibility, load_baseline
from jeevs.certification.reports import CheckResult, worst

# -- the repository certifies clean -----------------------------------------

def test_full_suite_passes() -> None:
    result = run_certification()
    failing = [r.name for r in result.reports if r.status is Status.FAIL]
    assert result.passed, f"failing reports: {failing}"
    assert result.version


@pytest.mark.parametrize(
    "certifier", [certify_architecture, certify_compatibility, certify_deployment]
)
def test_each_report_passes_and_is_serializable(certifier) -> None:
    report = certifier()
    assert isinstance(report, CertificationReport)
    assert report.passed, [f.as_dict() for f in report.failures()]
    # Round-trips through JSON without loss.
    doc = json.loads(report.to_json())
    assert doc["status"] == report.status.value
    assert len(doc["results"]) == len(report.results)


def test_architecture_has_the_expected_checks() -> None:
    checks = {r.check for r in certify_architecture().results}
    assert checks == {
        "version", "boot-order-importable", "boot-order-registry",
        "frozen-layering", "acyclic-dependencies",
    }


# -- report semantics --------------------------------------------------------

def test_worst_status_is_most_severe() -> None:
    assert worst([Status.PASS, Status.WARN, Status.PASS]) is Status.WARN
    assert worst([Status.PASS, Status.FAIL, Status.WARN]) is Status.FAIL
    assert worst([]) is Status.PASS


def test_report_status_is_worst_of_checks() -> None:
    report = CertificationReport.of("x", [
        CheckResult("a", Status.PASS, "ok"),
        CheckResult("b", Status.WARN, "meh"),
    ])
    assert report.status is Status.WARN
    assert report.passed  # warnings do not fail
    report2 = CertificationReport.of("y", [
        CheckResult("a", Status.FAIL, "broken"),
    ])
    assert not report2.passed
    assert report2.failures()[0].check == "a"


# -- the checks can actually fail -------------------------------------------

def test_api_compatibility_detects_a_removed_symbol(tmp_path, monkeypatch) -> None:
    # Baseline that claims a symbol the live surface will not have.
    surface = public_surface()
    surface["jeevs"] = sorted(set(surface["jeevs"]) | {"__totally_removed__"})
    baseline_file = tmp_path / "api_baseline.json"
    baseline_file.write_text(json.dumps(surface), encoding="utf-8")
    monkeypatch.setattr(
        "jeevs.certification.compatibility._BASELINE_PATH", baseline_file)

    result = check_api_compatibility()
    assert result.status is Status.FAIL
    assert "__totally_removed__" in result.evidence["removed"]["jeevs"]


def test_frozen_layering_check_flags_upward_imports(monkeypatch) -> None:
    # Pretend a frozen package imports a later layer.
    real = _imported_packages

    def fake(pkg_dir):
        if pkg_dir.name == "memory":
            return {"distributed"}
        return real(pkg_dir)

    monkeypatch.setattr(
        "jeevs.certification.architecture._imported_packages", fake)
    result = check_frozen_layering()
    assert result.status is Status.FAIL


def test_real_baseline_is_committed_and_current() -> None:
    baseline = load_baseline()
    assert baseline, "api_baseline.json must be committed"
    # Every module in the baseline still exists in the live surface.
    live = public_surface()
    for module in baseline:
        assert module in live


def test_dependency_graph_is_acyclic() -> None:
    result = check_acyclic_dependencies()
    assert result.status is Status.PASS
    assert result.evidence["packages"]
