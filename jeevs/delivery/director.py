"""The delivery director — Prime running a software project end to end.

:class:`DeliveryDirector` is the lifecycle state machine over the existing
runtime. One call — ``await director.deliver(ProductRequest("build a modern
Todo application"))`` — drives:

    intake → requirements → architecture (designed, then reviewed by Prime,
    revised until approved) → planning (compiled to a Prime objective over
    the organization's specialists) → implementation (``Prime.handle`` —
    the full directive pipeline: governance, budgets, routing,
    verification, gates) → self-review (lint/tests/security/… against the
    real workspace, with fix objectives dispatched back through Prime) →
    documentation & packaging (deliverables assembled from recorded state)
    → sign-off.

Composition, not replacement: the director owns no execution path of its
own. Implementation and every fix round go through ``Prime.handle``
unchanged; specialists remain the only writers of code; Prime's conduct
rules, escalations, and reporting all apply.

Honesty guarantees:

- A terminal report is produced for every outcome — clarifications, an
  architecture that cannot pass review, a failed directive, and reviews
  that stay red after the fix-round budget are all honest terminal states
  with their evidence attached.
- The sign-off (:class:`DeliverySignOff`) is granted only when the
  implementation directive completed, every executed review passed, and
  the deliverables exist on disk — and it enumerates those checks.
- Checkpoints after each phase make a delivery resumable:
  :meth:`DeliveryDirector.resume` reloads recorded state and continues
  from the first phase without a checkpoint (a phase interrupted midway
  re-runs from its start; nothing pretends to remember more than the
  checkpoint recorded).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jeevs.delivery.architecture import (
    Architect,
    ArchitectureDesign,
    ArchitectureError,
    ArchitectureReviewer,
    render_design_markdown,
)
from jeevs.delivery.deliverables import (
    DeliverableBundle,
    ReportDigest,
    assemble_deliverables,
)
from jeevs.delivery.planning import DeliveryPlanner, DeliveryPlanningError
from jeevs.delivery.progress import (
    DeliveryPhase,
    ProgressReporter,
    step_labels_for_lanes,
)
from jeevs.delivery.quality_report import (
    EngineeringQualityReport,
    render_quality_markdown,
    score_delivery,
)
from jeevs.delivery.requirements import (
    ProductRequest,
    ProductRequirements,
    RequirementsAnalyst,
    RequirementsError,
)
from jeevs.delivery.review import ReviewBoard, ReviewReport
from jeevs.delivery.workspace import ProjectWorkspace, WorkspaceError
from jeevs.prime import (
    DirectiveOutcome,
    EngineeringReport,
    Objective,
    Prime,
    PrimeServices,
    render_markdown,
)

# Checkpoint order — resume continues at the first phase not yet recorded.
_CHECKPOINT_ORDER: tuple[str, ...] = (
    "requirements", "architecture", "planning", "implementation",
    "self_review", "packaging",
)


class DeliveryError(RuntimeError):
    """The delivery cannot proceed for a structural reason (bad wiring,
    unknown resume state) — distinct from an honest FAILED outcome."""


class DeliveryOutcome:
    """String constants for the terminal outcomes (kept as plain strings so
    reports serialize cleanly)."""

    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_CLARIFICATION = "needs_clarification"


@dataclass(frozen=True, slots=True)
class DeliverySignOff:
    """Prime's sign-off: granted only on enumerated, verifiable checks."""

    signed: bool
    checks: tuple[str, ...]
    by: str = "prime"
    at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


@dataclass(frozen=True, slots=True)
class DeliveryReport:
    """The delivery's terminal record, whatever the outcome."""

    outcome: str
    project_id: str
    workspace_root: Path
    phases_completed: tuple[str, ...]
    prd: ProductRequirements | None = None
    design: ArchitectureDesign | None = None
    implementation: tuple[ReportDigest, ...] = ()
    review: ReviewReport | None = None
    deliverables: DeliverableBundle | None = None
    sign_off: DeliverySignOff | None = None
    quality: EngineeringQualityReport | None = None
    clarifications: tuple[str, ...] = ()
    failure_reason: str = ""

    @property
    def completed(self) -> bool:
        return self.outcome == DeliveryOutcome.COMPLETED


class DeliveryDirector:
    """Runs one product request through the whole delivery lifecycle."""

    def __init__(
        self,
        prime: Prime,
        services: PrimeServices,
        planner: DeliveryPlanner,
        analyst: RequirementsAnalyst,
        architect: Architect,
        board: ReviewBoard,
        *,
        workspace_root: Path | str,
        reviewer: ArchitectureReviewer | None = None,
        progress: ProgressReporter | None = None,
        max_architecture_revisions: int = 2,
        max_fix_rounds: int = 2,
        version: str = "0.1.0",
    ) -> None:
        self._prime = prime
        self._services = services
        self._planner = planner
        self._analyst = analyst
        self._architect = architect
        self._board = board
        self._workspace_root = Path(workspace_root)
        self._reviewer = reviewer or ArchitectureReviewer()
        self.progress = progress or ProgressReporter()
        self._max_architecture_revisions = max_architecture_revisions
        self._max_fix_rounds = max_fix_rounds
        self._version = version

    # -- entry points ---------------------------------------------------------

    async def deliver(self, request: ProductRequest) -> DeliveryReport:
        """Take one product request from intake to a terminal report."""
        workspace = ProjectWorkspace(self._workspace_root, request.slug())
        return await self._run(request, workspace, completed=())

    async def resume(self, request: ProductRequest) -> DeliveryReport:
        """Continue a checkpointed delivery from where it verifiably stood.

        State comes from the workspace's recorded checkpoints only; phases
        with no checkpoint re-run from their start."""
        workspace = ProjectWorkspace(self._workspace_root, request.slug())
        latest = workspace.latest_checkpoint()
        if latest is None:
            return await self._run(request, workspace, completed=())
        names = {c.name.split("-", 1)[1].removesuffix(".json")
                 for c in workspace.list_checkpoints()}
        completed = tuple(p for p in _CHECKPOINT_ORDER if p in names)
        state = latest.get("state", {})
        workspace.record("delivery.resumed", {"completed_phases": list(completed)})
        workspace.log(f"resumed after checkpoint {latest.get('checkpoint')!r}")
        return await self._run(request, workspace, completed=completed,
                               restored=state)

    # -- the lifecycle --------------------------------------------------------

    async def _run(
        self,
        request: ProductRequest,
        workspace: ProjectWorkspace,
        completed: tuple[str, ...],
        restored: dict[str, Any] | None = None,
    ) -> DeliveryReport:
        phases_done: list[str] = list(completed)
        prd: ProductRequirements | None = None
        design: ArchitectureDesign | None = None
        digests: list[ReportDigest] = []
        review_report: ReviewReport | None = None
        architecture_revisions = 0

        if restored:
            architecture_revisions = int(
                restored.get("architecture_revisions", 0)
            )
            if "prd" in restored:
                prd = ProductRequirements.from_dict(restored["prd"])
            if "design" in restored:
                design = ArchitectureDesign.from_dict(restored["design"])
            digests = [ReportDigest.from_dict(d)
                       for d in restored.get("reports", [])]
            if "review" in restored:
                review_report = ReviewReport.from_dict(restored["review"])

        def state() -> dict[str, Any]:
            snapshot: dict[str, Any] = {
                "request": request.statement,
                "architecture_revisions": architecture_revisions,
            }
            if prd is not None:
                snapshot["prd"] = prd.as_dict()
            if design is not None:
                snapshot["design"] = design.as_dict()
            if digests:
                snapshot["reports"] = [d.as_dict() for d in digests]
            if review_report is not None:
                snapshot["review"] = review_report.as_dict()
            return snapshot

        def fail(reason: str) -> DeliveryReport:
            self.progress.phase(DeliveryPhase.FAILED, reason)
            workspace.record("delivery.failed", {"reason": reason})
            workspace.log(f"FAILED: {reason}")
            workspace.save_context({**state(), "outcome": DeliveryOutcome.FAILED})
            return DeliveryReport(
                outcome=DeliveryOutcome.FAILED,
                project_id=workspace.project_id,
                workspace_root=workspace.root,
                phases_completed=tuple(phases_done),
                prd=prd, design=design,
                implementation=tuple(digests), review=review_report,
                failure_reason=reason,
            )

        if not completed:
            self.progress.phase(DeliveryPhase.INTAKE)
            workspace.record("delivery.received", {"statement": request.statement})
            workspace.log(f"request received: {request.statement}")

        # 1. Requirements.
        if "requirements" not in phases_done:
            self.progress.phase(DeliveryPhase.REQUIREMENTS)
            try:
                outcome = await self._analyst.analyze(request)
            except RequirementsError as exc:
                return fail(f"requirements analysis failed: {exc}")
            if not outcome.clear:
                self.progress.phase(DeliveryPhase.NEEDS_CLARIFICATION)
                workspace.record("delivery.needs_clarification",
                                 {"questions": list(outcome.clarifications)})
                return DeliveryReport(
                    outcome=DeliveryOutcome.NEEDS_CLARIFICATION,
                    project_id=workspace.project_id,
                    workspace_root=workspace.root,
                    phases_completed=tuple(phases_done),
                    clarifications=outcome.clarifications,
                )
            prd = outcome.prd
            assert prd is not None
            workspace.write_json_artifact("prd.json", prd.as_dict())
            workspace.record("delivery.prd", {
                "requirements": len(prd.product_requirements),
                "acceptance_criteria": len(prd.acceptance_criteria),
                "risks": len(prd.risks),
            })
            workspace.save_checkpoint("requirements", state())
            phases_done.append("requirements")
        if prd is None:
            return fail("resume state carries no PRD for a delivery past "
                        "the requirements phase")

        # 2. Architecture, reviewed by Prime until approved.
        if "architecture" not in phases_done:
            self.progress.phase(DeliveryPhase.ARCHITECTURE)
            feedback: tuple[str, ...] = ()
            approved = False
            for attempt in range(1 + self._max_architecture_revisions):
                try:
                    arch_outcome = await self._architect.design(prd, feedback)
                except ArchitectureError as exc:
                    return fail(f"architecture design failed: {exc}")
                if not arch_outcome.clear:
                    self.progress.phase(DeliveryPhase.NEEDS_CLARIFICATION)
                    workspace.record(
                        "delivery.needs_clarification",
                        {"questions": list(arch_outcome.clarifications)},
                    )
                    return DeliveryReport(
                        outcome=DeliveryOutcome.NEEDS_CLARIFICATION,
                        project_id=workspace.project_id,
                        workspace_root=workspace.root,
                        phases_completed=tuple(phases_done),
                        prd=prd,
                        clarifications=arch_outcome.clarifications,
                    )
                design = arch_outcome.design
                assert design is not None
                self.progress.phase(DeliveryPhase.ARCHITECTURE_REVIEW,
                                    f"attempt {attempt + 1}")
                review = self._reviewer.review(design, prd)
                workspace.record("delivery.architecture_review", {
                    "attempt": attempt + 1,
                    "approved": review.approved,
                    "blocking": [f"{f.check}: {f.message}" for f in review.blocking],
                })
                if review.approved:
                    approved = True
                    architecture_revisions = attempt
                    break
                feedback = review.feedback()
                workspace.log("architecture review rejected: "
                              + "; ".join(feedback))
            if not approved:
                return fail(
                    "architecture failed Prime's review after "
                    f"{1 + self._max_architecture_revisions} attempt(s): "
                    + "; ".join(feedback)
                )
            assert design is not None
            workspace.write_json_artifact("design.json", design.as_dict())
            workspace.write_artifact("architecture.md",
                                     render_design_markdown(design, prd))
            workspace.save_checkpoint("architecture", state())
            phases_done.append("architecture")
        if design is None:
            return fail("resume state carries no design for a delivery past "
                        "the architecture phase")

        # 3. Planning — compiled to a Prime objective (deterministic, so a
        #    resumed delivery rebuilds the identical plan from PRD + design).
        self.progress.phase(DeliveryPhase.PLANNING)
        try:
            objective = self._planner.build_objective(
                prd, design, requester=request.requester
            )
        except DeliveryPlanningError as exc:
            return fail(f"planning failed: {exc}")
        if "planning" not in phases_done:
            workspace.write_json_artifact("plan.json", {
                "statement": objective.statement,
                "success_criteria": list(objective.success_criteria),
                "work_items": [
                    {"item_id": i.item_id, "description": i.description,
                     "depends_on": list(i.depends_on), "gate": i.gate}
                    for i in objective.work_items
                ],
            })
            workspace.record("delivery.planned",
                             {"work_items": len(objective.work_items)})
            workspace.save_checkpoint("planning", state())
            phases_done.append("planning")

        # 4. Implementation — the full directive pipeline, narrated live.
        if "implementation" not in phases_done:
            self.progress.phase(DeliveryPhase.IMPLEMENTATION)
            report = await self._execute_objective(workspace, design, objective)
            digests.append(ReportDigest.from_report(report))
            workspace.write_artifact(
                f"report-{report.directive_id}.md", render_markdown(report)
            )
            if report.outcome is not DirectiveOutcome.COMPLETED:
                return fail(
                    f"implementation directive {report.outcome.value}: "
                    + (report.failure_reason or report.summary)
                )
            await workspace.commit("implementation: " + prd.project_name)
            workspace.save_checkpoint("implementation", state())
            phases_done.append("implementation")

        # 5. Self-review with fix rounds through Prime.
        if "self_review" not in phases_done:
            self.progress.phase(DeliveryPhase.SELF_REVIEW)
            review_report = await self._board.run_all(workspace)
            fix_round = 0
            while not review_report.all_passed and fix_round < self._max_fix_rounds:
                fix_round += 1
                failures = tuple(
                    r for r in review_report.results if not r.passed
                )
                self.progress.phase(
                    DeliveryPhase.FIXING,
                    f"round {fix_round}: "
                    + ", ".join(sorted(r.kind.value for r in failures)),
                )
                try:
                    fix_objective = self._planner.build_fix_objective(
                        prd, failures, fix_round, requester=request.requester
                    )
                except DeliveryPlanningError as exc:
                    return fail(f"fix planning failed: {exc}")
                fix_report = await self._execute_objective(
                    workspace, design, fix_objective
                )
                digests.append(ReportDigest.from_report(fix_report))
                workspace.write_artifact(
                    f"report-{fix_report.directive_id}.md",
                    render_markdown(fix_report),
                )
                if fix_report.outcome is not DirectiveOutcome.COMPLETED:
                    return fail(
                        f"fix round {fix_round} {fix_report.outcome.value}: "
                        + (fix_report.failure_reason or fix_report.summary)
                    )
                rerun = await self._board.run_kinds(
                    workspace, tuple(r.kind for r in failures)
                )
                review_report = review_report.merged_with(rerun)
            if not review_report.all_passed:
                still = ", ".join(
                    f"{r.kind.value} ({r.summary})"
                    for r in review_report.results if not r.passed
                )
                return fail(
                    f"reviews still failing after {self._max_fix_rounds} "
                    f"fix round(s): {still}"
                )
            workspace.save_checkpoint("self_review", state())
            phases_done.append("self_review")

        # 6. Documentation, packaging, quality benchmark, sign-off.
        quality = score_delivery(
            prd, design, tuple(digests), review_report,
            architecture_revisions=architecture_revisions,
        )
        workspace.write_json_artifact("quality-report.json", quality.as_dict())
        (workspace.root / "QUALITY_REPORT.md").write_text(
            render_quality_markdown(quality), encoding="utf-8"
        )
        if "packaging" not in phases_done:
            self.progress.phase(DeliveryPhase.DOCUMENTATION)
            bundle = assemble_deliverables(
                workspace, prd, design, tuple(digests), review_report,
                version=self._version,
            )
            self.progress.phase(DeliveryPhase.PACKAGING)
            await workspace.commit(
                f"release: {prd.project_name} v{self._version}"
            )
            workspace.record("delivery.packaged", {
                "deliverables": [str(p.name) for p in bundle.paths()],
                "quality_confidence": round(quality.confidence, 1),
            })
            workspace.save_checkpoint("packaging", state())
            phases_done.append("packaging")
        else:
            bundle = assemble_deliverables(
                workspace, prd, design, tuple(digests), review_report,
                version=self._version,
            )

        sign_off = self._sign_off(workspace, digests, review_report, bundle)
        workspace.save_context({**state(), "outcome": DeliveryOutcome.COMPLETED,
                                "signed_off": sign_off.signed})
        self.progress.phase(DeliveryPhase.COMPLETED)
        workspace.record("delivery.completed", {"signed_off": sign_off.signed})
        return DeliveryReport(
            outcome=DeliveryOutcome.COMPLETED,
            project_id=workspace.project_id,
            workspace_root=workspace.root,
            phases_completed=tuple(phases_done),
            prd=prd, design=design,
            implementation=tuple(digests),
            review=review_report,
            deliverables=bundle,
            sign_off=sign_off,
            quality=quality,
        )

    # -- execution helpers ----------------------------------------------------

    async def _execute_objective(
        self,
        workspace: ProjectWorkspace,
        design: ArchitectureDesign,
        objective: Objective,
    ) -> EngineeringReport:
        """Run one objective through Prime with live narration, then
        materialize the specialists' artifacts into the workspace."""
        labels = step_labels_for_lanes(self._lane_by_item(design, objective))
        self.progress.register_steps(labels)
        self.progress.attach(self._services.bus)
        try:
            report = await self._prime.handle(objective)
        finally:
            self.progress.detach()
        await self._materialize(workspace, report)
        return report

    @staticmethod
    def _lane_by_item(design: ArchitectureDesign, objective: Objective
                      ) -> dict[str, str]:
        module_lanes = {m.name: m.lane.value for m in design.modules}
        lanes: dict[str, str] = {}
        for item in objective.work_items:
            if item.item_id.startswith("module-"):
                lanes[item.item_id] = module_lanes.get(
                    item.item_id.removeprefix("module-"), "backend"
                )
            elif item.item_id.startswith("fix-"):
                lanes[item.item_id] = "backend"
            elif item.item_id == "assurance-security":
                lanes[item.item_id] = "security"
            elif item.item_id == "assurance-tests":
                lanes[item.item_id] = "tests"
            elif item.item_id == "assurance-docs":
                lanes[item.item_id] = "docs"
            elif item.item_id == "assurance-review":
                lanes[item.item_id] = "review"
        return lanes

    async def _materialize(
        self, workspace: ProjectWorkspace, report: EngineeringReport
    ) -> None:
        """Write each step's produced artifacts into the workspace.

        Source-producing steps land in ``src/``; assurance reports land in
        ``artifacts/``. An artifact whose name escapes the workspace is
        quarantined under ``artifacts/quarantine/`` and logged — never
        silently dropped, never written outside the project."""
        directive = self._prime.directives.get(report.directive_id)
        if directive is None or directive.run_id is None:
            return
        run = await self._services.runs.load(directive.run_id)
        for step_id, state in run.steps.items():
            artifacts = state.output.get("result")
            if not isinstance(artifacts, dict):
                continue
            to_src = step_id.startswith(("module-", "fix-")) or step_id in (
                "assurance-docs", "assurance-tests",
            )
            for name, content in artifacts.items():
                if not isinstance(content, str):
                    continue
                try:
                    if to_src:
                        workspace.write_source(name, content)
                    else:
                        workspace.write_artifact(f"reviews/{step_id}/{name}",
                                                 content)
                except WorkspaceError:
                    safe = Path(name).name or "artifact.txt"
                    workspace.write_artifact(
                        f"quarantine/{step_id}-{safe}", content
                    )
                    workspace.log(
                        f"artifact {name!r} from step {step_id} escaped the "
                        "workspace and was quarantined"
                    )
            workspace.record("delivery.materialized", {
                "step_id": step_id, "artifacts": len(artifacts),
                "target": "src" if to_src else "artifacts",
            })

    def _sign_off(
        self,
        workspace: ProjectWorkspace,
        digests: list[ReportDigest],
        review_report: ReviewReport | None,
        bundle: DeliverableBundle,
    ) -> DeliverySignOff:
        """Enumerated checks; signed only when every one of them holds."""
        checks: list[str] = []
        ok = True

        completed = [d for d in digests if d.outcome == DirectiveOutcome.COMPLETED.value]
        if digests and len(completed) == len(digests):
            checks.append(
                f"all {len(digests)} directive(s) completed with verified "
                "success criteria"
            )
        else:
            ok = False
            checks.append(
                f"only {len(completed)}/{len(digests)} directive(s) completed"
            )

        if review_report is None:
            ok = False
            checks.append("no self-review was executed")
        elif review_report.all_passed:
            executed = ", ".join(r.kind.value for r in review_report.results)
            checks.append(f"reviews passed: {executed or 'none registered'}")
            if review_report.missing:
                checks.append(
                    "not reviewed (no runner): "
                    + ", ".join(k.value for k in review_report.missing)
                )
        else:
            ok = False
            checks.append(
                "failing reviews: "
                + ", ".join(r.kind.value for r in review_report.failures)
            )

        missing_files = [p.name for p in bundle.paths() if not p.exists()]
        if missing_files:
            ok = False
            checks.append("deliverables missing on disk: "
                          + ", ".join(missing_files))
        else:
            checks.append(f"{len(bundle.paths())} deliverable document(s) "
                          "present in the workspace")

        source_count = len(workspace.source_files())
        if source_count:
            checks.append(f"{source_count} source file(s) in src/")
        else:
            ok = False
            checks.append("src/ contains no source files")

        return DeliverySignOff(signed=ok, checks=tuple(checks))
