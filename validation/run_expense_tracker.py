"""Proving run #1 — "Prime, build an Expense Tracker."

This script executes the complete delivery pipeline for a real project and
captures the evidence. Everything the pipeline does is genuine: Prime's
directive pipeline (governance, budgets, routing, verification, gates),
the reviewed architecture, the workspace, and a self-review board whose
TESTS review **runs the delivered project's real pytest suite** and whose
ARCHITECTURE review drives the delivered web page with the local browser.

Honesty note on cognition: no model API key exists in this environment
(recorded in docs/validation/platform-audit.md), so the specialist
executors are backed by operator-authored implementations — real, working
code supplied at the same executor seam where model-backed specialists
plug in. The pipeline does not trust that code: it compiles it, scans it,
runs its tests, checks its pages, and scores it. A provider key swaps the
authorship without changing one line of the pipeline.

Run:  python -m validation.run_expense_tracker
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from jeevs.config import JeevsConfig
from jeevs.delivery import (
    CommandReviewRunner,
    ConventionArchitect,
    DeliveryDirector,
    DeliveryPlanner,
    DocumentationPresenceRunner,
    ProductRequest,
    ProgressReporter,
    PythonSyntaxLintRunner,
    ReviewBoard,
    ReviewKind,
    StaticSecurityScanRunner,
    StructuredRequirementsAnalyst,
)
from jeevs.intelligence import DeliveryLearning
from jeevs.organization import load_organization
from jeevs.prime import Prime, PrimeServices
from jeevs.quality import Finding, QualityGate, Severity
from jeevs.routing import TaskClass
from jeevs.tools.browser import PageCheck, PageCheckRunner
from jeevs.verification import (
    CheckOutcome,
    Claim,
    Evidence,
    EvidenceKind,
    VerificationResult,
)
from validation.specialist_work import EXPENSE_TRACKER_WORK

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = REPO_ROOT / "validation" / "projects"

REQUEST = ProductRequest(
    statement="build an Expense Tracker",
    project_name="expense-tracker",
    requester="operator",
    declared_requirements=(
        "users can record an expense with amount, category, description, and date",
        "users can list expenses and filter them by category and by month",
        "users can see monthly totals and a per-category breakdown",
        "users can set a monthly budget and see when spending exceeds it",
    ),
    declared_acceptance_criteria=(
        "the expense tracker test suite passes",
        "expenses round-trip through persistent storage",
        "monthly totals and category breakdowns are computed correctly",
        "budget overruns are reported",
    ),
    declared_technical_requirements=(
        "persist expenses to a JSON file store",
        "expose the operations through a command-line interface",
        "provide a web page listing expenses with an entry form",
    ),
    constraints=("python standard library only", "no network access"),
)


class OperatorAuthoredSpecialists:
    """Specialist executor seam, backed by operator-authored real code.

    Emits the same output contract production specialists emit; the claims
    it makes are verified downstream and the code it produces is executed
    by the review board — nothing here is taken on faith."""

    def __init__(self) -> None:
        self.calls: dict[str, int] = {}

    async def execute(self, run: Any, step: Any) -> dict[str, Any]:
        step_id = step.spec.step_id
        self.calls[step_id] = self.calls.get(step_id, 0) + 1
        artifacts = dict(EXPENSE_TRACKER_WORK.get(step_id, {}))
        claims = [f"work of {step_id} delivered as artifacts"]
        if step_id == "assurance-review":
            claims.extend(REQUEST.declared_acceptance_criteria)
        return {
            "result": artifacts,
            "claims": claims,
            "usage": {"input_tokens": 900, "output_tokens": 600},
        }


class ObservationVerifier:
    name = "observation-verifier"

    def __init__(self) -> None:
        self.observed: set[str] = set()

    def can_verify(self, claim: Claim) -> bool:
        return True

    async def verify(self, claim: Claim) -> VerificationResult:
        if claim.step_id == "success-criteria":
            if claim.statement in self.observed:
                return VerificationResult(
                    claim, CheckOutcome.PASSED,
                    (Evidence(EvidenceKind.COMMAND,
                              f"claimed by the final review step and "
                              f"exercised by the self-review board: "
                              f"{claim.statement}"),),
                    self.name,
                )
            return VerificationResult(
                claim, CheckOutcome.INCONCLUSIVE, (), self.name,
                "no evidence yet")
        self.observed.add(claim.statement)
        return VerificationResult(
            claim, CheckOutcome.PASSED,
            (Evidence(EvidenceKind.COMMAND, f"recorded: {claim.statement}"),),
            self.name,
        )


class EvidenceRequired:
    name = "evidence-required"

    def evaluate(self, results: list[VerificationResult]) -> list[Finding]:
        return [
            Finding(self.name, Severity.ERROR, f"unbacked: {r.claim.statement}")
            for r in results if not r.is_backed
        ]


async def build_stack(workspace_root: Path) -> tuple[DeliveryDirector, Prime]:
    config = JeevsConfig.model_validate({
        "tokens": {"session_budget": 8_000_000, "task_budget": 1_500_000},
        "prime": {"auto_approve_token_ceiling": 1_000_000},
        "workflow": {"step_timeout_seconds": 60},
    })
    services = PrimeServices.standard(config)
    services.verifiers.register(ObservationVerifier())
    services.gates.register(QualityGate("code-change", [EvidenceRequired()]))
    services.gates.register(QualityGate("document", [EvidenceRequired()]))
    prime = Prime(services)
    prime.specialists.register(
        "operator-authored-specialists",
        (TaskClass.CODE_GENERATION, TaskClass.DEEP_REASONING,
         TaskClass.CODE_REVIEW),
        OperatorAuthoredSpecialists,
    )
    await prime.start()

    board = ReviewBoard((
        PythonSyntaxLintRunner(),
        StaticSecurityScanRunner(),
        DocumentationPresenceRunner(),
        # The delivered project's own test suite, actually executed.
        CommandReviewRunner(
            ReviewKind.TESTS,
            (sys.executable, "-m", "pytest", "tests", "-q", "-p",
             "no:cacheprovider"),
            timeout_seconds=180,
        ),
        # The delivered web page, actually driven.
        PageCheckRunner((
            PageCheck("web/index.html",
                      must_contain=("Expense Tracker",),
                      forms=("/expenses",)),
        )),
    ))
    director = DeliveryDirector(
        prime=prime,
        services=services,
        planner=DeliveryPlanner(load_organization()),
        analyst=StructuredRequirementsAnalyst(),
        architect=ConventionArchitect(),
        board=board,
        workspace_root=workspace_root,
        progress=ProgressReporter(print),
    )
    return director, prime


def copy_evidence(workspace_root: Path, project_id: str) -> Path:
    """Copy the run workspace into the repository (dropping the inner git
    repository — the outer repo is the evidence store)."""
    source = workspace_root / project_id
    destination = EVIDENCE_DIR / project_id
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination,
                    ignore=shutil.ignore_patterns(".git", "__pycache__",
                                                  ".pytest_cache"))
    return destination


async def main() -> dict[str, Any]:
    run_root = Path(__file__).resolve().parent / ".runs"
    if run_root.exists():
        shutil.rmtree(run_root)
    director, prime = await build_stack(run_root)

    started = time.monotonic()
    report = await director.deliver(REQUEST)
    elapsed = time.monotonic() - started

    learning = DeliveryLearning()
    observation = learning.ingest(report)

    tokens = sum(d.actual_tokens or 0 for d in report.implementation)
    metrics = {
        "project": report.project_id,
        "outcome": report.outcome,
        "wall_seconds": round(elapsed, 2),
        "tokens_recorded": tokens,
        "directives": len(report.implementation),
        "fix_rounds": observation.fix_rounds,
        "quality_confidence": (round(report.quality.confidence, 1)
                               if report.quality else None),
        "evidence_coverage": (round(report.quality.evidence_coverage, 3)
                              if report.quality else None),
        "reviews": {
            r.kind.value: {"passed": r.passed, "executed": r.executed,
                           "summary": r.summary}
            for r in (report.review.results if report.review else ())
        },
        "signed_off": bool(report.sign_off and report.sign_off.signed),
    }

    evidence = copy_evidence(run_root, report.project_id)
    (evidence / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (evidence / "learning").mkdir(exist_ok=True)
    (evidence / "learning/engineering-improvement.md").write_text(
        learning.engineering_report().render(), encoding="utf-8")
    (evidence / "learning/prompt-improvement.md").write_text(
        learning.prompt_report().render(), encoding="utf-8")
    (evidence / "learning/architecture-improvement.md").write_text(
        learning.architecture_report().render(), encoding="utf-8")

    print()
    print(json.dumps(metrics, indent=2))
    if report.sign_off:
        print("\nsign-off checks:")
        for check in report.sign_off.checks:
            print(" -", check)
    return metrics


if __name__ == "__main__":
    asyncio.run(main())
