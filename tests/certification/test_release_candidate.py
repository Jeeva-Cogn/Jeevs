"""The v1.0 release candidate assembles, decides GO honestly, and writes the
full package.

The orchestrator must compose the real certifications (no fabricated
sections), reach GO only when nothing failed, and produce every promised
report artifact. These tests run it end to end.
"""

from __future__ import annotations

import json

from jeevs.certification.release import (
    KNOWN_LIMITATIONS,
    RELEASE_VERSION,
    SUPPORT_MATRIX,
    ReleaseCandidate,
    assemble,
    render_summary,
    write_release_package,
)


def test_release_candidate_is_go_on_this_repo() -> None:
    rc = assemble(benchmark_scale=3)
    assert rc.version == RELEASE_VERSION == "1.0.0-rc1"
    assert rc.go, rc.sections.get("failures")
    # Every certification section is present and passing.
    for name in ("architecture", "compatibility", "deployment", "security"):
        assert rc.sections[name]["status"] == "pass"
    assert rc.sections["reliability"]["passed"] is True


def test_release_candidate_has_all_required_sections() -> None:
    rc = assemble(benchmark_scale=3)
    required = {
        "architecture", "compatibility", "deployment", "security",
        "reliability", "benchmark", "test", "coverage",
        "known_limitations", "support_matrix", "sbom", "build",
    }
    assert required <= set(rc.sections)


def test_release_candidate_is_serializable() -> None:
    rc = assemble(benchmark_scale=3, include_benchmarks=False)
    doc = json.loads(rc.to_json())
    assert doc["release_candidate"] == "1.0.0-rc1"
    assert doc["decision"] == "GO"


def test_build_section_is_reproducible_across_assemblies() -> None:
    a = assemble(benchmark_scale=2, include_benchmarks=False, include_chaos=False)
    b = assemble(benchmark_scale=2, include_benchmarks=False, include_chaos=False)
    assert a.sections["build"]["aggregate_hash"] == b.sections["build"]["aggregate_hash"]


def test_known_limitations_and_support_matrix_are_honest() -> None:
    # The known-limitations list must include the honest caveats we documented.
    joined = " ".join(KNOWN_LIMITATIONS).lower()
    assert "mid-run resume" in joined
    assert "cve" in joined                 # dependency check is not a CVE scan
    assert "machine-dependent" in joined   # benchmark honesty
    assert SUPPORT_MATRIX["python"] == [">=3.11"]
    assert "kubernetes" in SUPPORT_MATRIX["deployment"]


def test_go_decision_flips_to_no_go_on_a_failure(monkeypatch) -> None:
    # Force the certification suite to report a failure and confirm NO-GO.
    from jeevs.certification import release as release_mod
    from jeevs.certification.reports import CertificationReport, CheckResult, Status

    class _FailingSuite:
        passed = False

        def reports_by_name(self, name: str) -> dict:
            return CertificationReport.of(
                name, [CheckResult("x", Status.FAIL, "forced")]).as_dict()

    monkeypatch.setattr(release_mod, "run_certification",
                        lambda: _FailingSuite())
    rc = assemble(benchmark_scale=2, include_benchmarks=False,
                  include_chaos=False)
    assert not rc.go
    assert "certification" in rc.sections["failures"]


def test_write_release_package_emits_all_artifacts(tmp_path) -> None:
    rc = assemble(benchmark_scale=3)
    written = write_release_package(tmp_path, rc)
    names = {p.name for p in written}
    assert {"release-candidate.json", "RELEASE_CANDIDATE.md", "sbom.json",
            "architecture.json", "security.json", "reliability.json"} <= names
    # The RC report round-trips.
    rc_doc = json.loads((tmp_path / "release-candidate.json").read_text())
    assert rc_doc["decision"] == "GO"


def test_render_summary_is_human_readable() -> None:
    rc = assemble(benchmark_scale=2, include_benchmarks=False)
    text = render_summary(rc)
    assert "RELEASE CANDIDATE" in text
    assert "1.0.0-rc1" in text
    assert "GO" in text


def test_release_candidate_dataclass_reports_package_version() -> None:
    rc = assemble(benchmark_scale=2, include_benchmarks=False, include_chaos=False)
    from jeevs import __version__
    assert rc.sections["package_version"] == __version__
    assert isinstance(rc, ReleaseCandidate)
