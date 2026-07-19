"""Deliverable assembly — the final documents, from recorded state only.

The bundle a completed delivery hands over:

- ``README.md`` — the project front door (kept when a documentation
  specialist already produced one in ``src/``; otherwise assembled from the
  PRD so the README never contradicts the recorded requirements).
- ``ARCHITECTURE.md`` — rendered from the reviewed design, including the
  generated mermaid module diagram and requirement traceability.
- ``API.md`` — the API contracts as documented in the reviewed design.
- ``DEPLOYMENT.md`` — the deployment plan, step by step.
- ``TEST_REPORT.md`` — every review result with its evidence, execution
  flag, and duration; kinds with no runner are listed as **not reviewed**.
- ``RELEASE_NOTES.md`` — outcome, requirement list, spend, and the
  engineering reports' summaries.

Everything is rendered from data recorded during the delivery — PRD,
design, engineering reports, review results. Nothing is narrated from
intention, so any document can be regenerated from the workspace artifacts
and will agree with them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jeevs.delivery.architecture import ArchitectureDesign, render_design_markdown
from jeevs.delivery.requirements import ProductRequirements
from jeevs.delivery.review import ReviewReport
from jeevs.delivery.workspace import ProjectWorkspace
from jeevs.prime import EngineeringReport


@dataclass(frozen=True, slots=True)
class ReportDigest:
    """The checkpoint-serializable essence of one engineering report.

    Deliverable documents render from digests so a resumed delivery (whose
    in-memory :class:`~jeevs.prime.EngineeringReport` objects are gone) still
    produces release notes that agree with the recorded facts.
    """

    outcome: str
    statement: str
    summary: str
    actual_tokens: int | None = None
    models: tuple[str, ...] = ()

    @classmethod
    def from_report(cls, report: EngineeringReport) -> ReportDigest:
        return cls(
            outcome=report.outcome.value,
            statement=report.objective_statement,
            summary=report.summary,
            actual_tokens=(report.spend.actual_tokens
                           if report.spend is not None else None),
            models=tuple(model for model, _ in report.spend.by_model)
            if report.spend is not None else (),
        )

    def as_dict(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "statement": self.statement,
                "summary": self.summary, "actual_tokens": self.actual_tokens,
                "models": list(self.models)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReportDigest:
        return cls(
            outcome=str(data["outcome"]), statement=str(data["statement"]),
            summary=str(data["summary"]),
            actual_tokens=(int(data["actual_tokens"])
                           if data.get("actual_tokens") is not None else None),
            models=tuple(str(m) for m in data.get("models", [])),
        )


@dataclass(frozen=True, slots=True)
class DeliverableBundle:
    """Paths of the assembled documents, all inside the workspace."""

    readme: Path
    architecture: Path
    api: Path
    deployment: Path
    test_report: Path
    release_notes: Path

    def paths(self) -> tuple[Path, ...]:
        return (self.readme, self.architecture, self.api, self.deployment,
                self.test_report, self.release_notes)


def assemble_deliverables(
    workspace: ProjectWorkspace,
    prd: ProductRequirements,
    design: ArchitectureDesign,
    reports: tuple[ReportDigest, ...],
    review_report: ReviewReport | None,
    *,
    version: str = "0.1.0",
) -> DeliverableBundle:
    """Write the deliverable documents into the workspace root."""
    # A README the documentation specialist wrote into src/ is the real one;
    # assemble a PRD-derived README only when none exists.
    readme = workspace.src / "README.md"
    if not readme.exists():
        readme = workspace.root / "README.md"
        readme.write_text(_readme(prd, design), encoding="utf-8")

    architecture = workspace.root / "ARCHITECTURE.md"
    architecture.write_text(render_design_markdown(design, prd), encoding="utf-8")

    api = workspace.root / "API.md"
    api.write_text(_api_doc(design), encoding="utf-8")

    deployment = workspace.root / "DEPLOYMENT.md"
    deployment.write_text(_deployment_doc(design), encoding="utf-8")

    test_report = workspace.root / "TEST_REPORT.md"
    test_report.write_text(_test_report(review_report), encoding="utf-8")

    release_notes = workspace.root / "RELEASE_NOTES.md"
    release_notes.write_text(
        _release_notes(prd, reports, review_report, version), encoding="utf-8"
    )
    return DeliverableBundle(
        readme=readme, architecture=architecture, api=api,
        deployment=deployment, test_report=test_report,
        release_notes=release_notes,
    )


def _readme(prd: ProductRequirements, design: ArchitectureDesign) -> str:
    lines = [
        f"# {prd.project_name}",
        "",
        prd.summary,
        "",
        "## Requirements",
        "",
    ]
    lines += [f"- **{r.req_id}** — {r.statement}" for r in prd.product_requirements]
    if prd.technical_requirements:
        lines += ["", "### Technical", ""]
        lines += [f"- **{r.req_id}** — {r.statement}"
                  for r in prd.technical_requirements]
    if design.folder_structure:
        lines += ["", "## Layout", "", "```"]
        lines += list(design.folder_structure)
        lines += ["```"]
    lines += [
        "",
        "## Documents",
        "",
        "- [Architecture](ARCHITECTURE.md)",
        "- [API documentation](API.md)",
        "- [Deployment guide](DEPLOYMENT.md)",
        "- [Test report](TEST_REPORT.md)",
        "- [Release notes](RELEASE_NOTES.md)",
        "",
    ]
    return "\n".join(lines)


def _api_doc(design: ArchitectureDesign) -> str:
    lines = [f"# API — {design.project_name}", ""]
    if not design.api_contracts:
        lines += ["No API contracts are declared in the reviewed design.", ""]
        return "\n".join(lines)
    lines += ["| Method | Path | Purpose |", "|---|---|---|"]
    lines += [f"| `{e.method}` | `{e.path}` | {e.purpose} |"
              for e in design.api_contracts]
    lines.append("")
    return "\n".join(lines)


def _deployment_doc(design: ArchitectureDesign) -> str:
    lines = [f"# Deployment — {design.project_name}", ""]
    if not design.deployment_plan:
        lines += ["No deployment plan is declared in the reviewed design.", ""]
        return "\n".join(lines)
    lines += [f"{i + 1}. {step}" for i, step in enumerate(design.deployment_plan)]
    lines.append("")
    return "\n".join(lines)


def _test_report(review_report: ReviewReport | None) -> str:
    lines = ["# Test & review report", ""]
    if review_report is None:
        lines += [
            "**No reviews were executed for this delivery.** This report "
            "records that fact rather than implying a green build.",
            "",
        ]
        return "\n".join(lines)
    lines += [
        "| Review | Result | Executed | Duration | Evidence |",
        "|---|---|---|---|---|",
    ]
    for result in review_report.results:
        verdict = "PASSED" if result.passed else "FAILED"
        executed = "yes" if result.executed else "**no — did not run**"
        lines.append(
            f"| {result.kind.value} | {verdict} | {executed} "
            f"| {result.duration_seconds:.2f}s | {result.evidence or '-'} |"
        )
    for kind in review_report.missing:
        lines.append(f"| {kind.value} | **not reviewed** | no runner registered "
                     "| - | - |")
    failures = review_report.failures
    if failures:
        lines += ["", "## Failures", ""]
        for result in failures:
            lines.append(f"### {result.kind.value}")
            lines.append(result.summary)
            if result.details:
                lines += ["", "```", result.details, "```"]
            lines.append("")
    lines.append("")
    return "\n".join(lines)


def _release_notes(
    prd: ProductRequirements,
    reports: tuple[ReportDigest, ...],
    review_report: ReviewReport | None,
    version: str,
) -> str:
    lines = [
        f"# Release notes — {prd.project_name} v{version}",
        "",
        prd.summary,
        "",
        "## Delivered requirements",
        "",
    ]
    lines += [f"- {r.req_id}: {r.statement}" for r in prd.product_requirements]
    lines += ["", "## Engineering record", ""]
    for report in reports:
        lines.append(f"- [{report.outcome}] {report.statement} — {report.summary}")
        if report.actual_tokens is not None:
            lines.append(f"  - spend: {report.actual_tokens} tokens across "
                         f"{len(report.models)} model(s)")
    if review_report is not None:
        verdict = ("all reviews passed" if review_report.all_passed
                   else f"{len(review_report.failures)} review(s) failing")
        lines += ["", f"## Quality: {verdict}", ""]
        lines += [
            f"- {r.kind.value}: {'passed' if r.passed else 'FAILED'} "
            f"({r.summary})"
            for r in review_report.results
        ]
        lines += [f"- {kind.value}: not reviewed (no runner registered)"
                  for kind in review_report.missing]
    if prd.risks:
        lines += ["", "## Known risks", ""]
        lines += [
            f"- [{risk.severity.name.lower()}] {risk.description}"
            + (f" — mitigation: {risk.mitigation}" if risk.mitigation else "")
            for risk in prd.risks
        ]
    lines.append("")
    return "\n".join(lines)
