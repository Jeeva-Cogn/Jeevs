"""Delivery planning — the reviewed design becomes a Prime objective.

The planner compiles the PRD and the approved architecture into one Prime
:class:`~jeevs.prime.Objective` whose work items are addressed to the
organization's real specialists through
:func:`jeevs.organization.work_item_for` — so Prime's existing planner,
budgets, governance, routing, verification, and quality gates apply to
every step, unmodified.

The plan Prime receives is:

- one implementation item per module, in dependency order, addressed to the
  specialist the :class:`LaneRoster` maps for the module's lane, carrying
  the module's purpose, covered requirements, and relevant API/schema
  excerpts as the work order;
- cross-cutting assurance items that every delivery gets — a security
  review, a test suite, project documentation, and a final code review —
  sequenced after the modules they assure;
- the PRD's acceptance criteria as the objective's success criteria, which
  Prime verifies against evidence before reporting COMPLETED.

Failed self-reviews come back through :meth:`DeliveryPlanner.build_fix_objective`:
each failure becomes a fix item addressed to the lane's fixer with the
review evidence in the work order — the fix loop reuses the whole directive
pipeline rather than growing a second execution path.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from jeevs.delivery.architecture import ArchitectureDesign, Lane, ModuleSpec
from jeevs.delivery.requirements import ProductRequirements
from jeevs.delivery.review import ReviewKind, ReviewResult
from jeevs.governance import RiskLevel
from jeevs.organization import OrganizationRegistry
from jeevs.organization.binding import work_item_for
from jeevs.prime import IntentKind, Objective, WorkItem


class DeliveryPlanningError(RuntimeError):
    """The design cannot be compiled into a specialist plan (and why)."""


@dataclass(frozen=True, slots=True)
class LaneRoster:
    """Which specialist id handles each lane, and each assurance concern.

    ``default()`` maps to the shipped organization catalog; a different
    organization supplies its own roster. Every id is validated against the
    registry at planning time — an unknown specialist fails the plan
    honestly instead of failing mid-run.
    """

    lanes: dict[Lane, str] = field(default_factory=dict)
    security: str = "threat-modeling-engineer"
    testing: str = "test-architecture-engineer"
    documentation: str = "technical-documentation-engineer"
    review: str = "static-analysis-engineer"
    fixers: dict[ReviewKind, str] = field(default_factory=dict)

    @classmethod
    def default(cls) -> LaneRoster:
        return cls(
            lanes={
                Lane.BACKEND: "python-domain-modeling-engineer",
                Lane.FRONTEND: "web-design-systems-engineer",
                Lane.DATABASE: "data-model-architect",
                Lane.INFRASTRUCTURE: "containerization-engineer",
            },
            fixers={
                ReviewKind.LINT: "python-domain-modeling-engineer",
                ReviewKind.TESTS: "python-domain-modeling-engineer",
                ReviewKind.SECURITY: "python-domain-modeling-engineer",
                ReviewKind.PERFORMANCE: "python-domain-modeling-engineer",
                ReviewKind.DOCUMENTATION: "technical-documentation-engineer",
                ReviewKind.ARCHITECTURE: "python-domain-modeling-engineer",
            },
        )

    def specialist_for(self, lane: Lane) -> str:
        try:
            return self.lanes[lane]
        except KeyError:
            raise DeliveryPlanningError(
                f"the roster maps no specialist for lane {lane.value!r}"
            ) from None

    def fixer_for(self, kind: ReviewKind) -> str:
        try:
            return self.fixers[kind]
        except KeyError:
            raise DeliveryPlanningError(
                f"the roster maps no fixer for review kind {kind.value!r}"
            ) from None


class DeliveryPlanner:
    """Compiles PRD + approved design into Prime objectives."""

    def __init__(self, registry: OrganizationRegistry,
                 roster: LaneRoster | None = None) -> None:
        self._registry = registry
        self._roster = roster or LaneRoster.default()

    @property
    def roster(self) -> LaneRoster:
        return self._roster

    def build_objective(
        self,
        prd: ProductRequirements,
        design: ArchitectureDesign,
        *,
        requester: str = "operator",
    ) -> Objective:
        """The implementation objective: modules then assurance, with the
        PRD's acceptance criteria as Prime's success criteria."""
        self._validate_roster(design)
        items: list[WorkItem] = []
        module_item_ids: dict[str, str] = {}

        for module in design.modules:
            item_id = f"module-{module.name}"
            module_item_ids[module.name] = item_id
            items.append(work_item_for(
                self._registry,
                self._roster.specialist_for(module.lane),
                item_id,
                self._module_work_order(module, prd, design),
                depends_on=tuple(
                    module_item_ids[dep] for dep in module.depends_on
                    if dep in module_item_ids
                ),
                risk=RiskLevel.MEDIUM,
            ))

        all_modules = tuple(module_item_ids.values())
        items.append(work_item_for(
            self._registry, self._roster.security, "assurance-security",
            "Security review of the implemented modules: threat-model the "
            "attack surface (input handling, authentication boundaries, data "
            "exposure) and record ranked findings with mitigations. "
            f"Project: {prd.project_name}. Modules: "
            + ", ".join(design.module_names()),
            depends_on=all_modules,
            risk=RiskLevel.MEDIUM,
        ))
        items.append(work_item_for(
            self._registry, self._roster.testing, "assurance-tests",
            "Design and implement the test suite covering every acceptance "
            "criterion of the PRD; each criterion maps to at least one test. "
            "Acceptance criteria: " + "; ".join(prd.acceptance_criteria),
            depends_on=all_modules,
            risk=RiskLevel.MEDIUM,
        ))
        items.append(work_item_for(
            self._registry, self._roster.documentation, "assurance-docs",
            f"Write the project documentation for {prd.project_name}: README "
            "(purpose, setup, usage), API usage notes, and configuration "
            "reference — from the implemented modules, not from intention.",
            depends_on=all_modules,
            risk=RiskLevel.LOW,
        ))
        items.append(work_item_for(
            self._registry, self._roster.review, "assurance-review",
            "Final code review of the full implementation: correctness "
            "against the covered requirements, adherence to the reviewed "
            "architecture, and static-analysis findings with severities.",
            depends_on=all_modules + ("assurance-tests", "assurance-security"),
            risk=RiskLevel.LOW,
        ))

        return Objective(
            statement=f"Deliver {prd.project_name}: {prd.request_statement}",
            success_criteria=prd.acceptance_criteria,
            work_items=tuple(items),
            constraints=prd.constraints
            + tuple(f"assumption: {a}" for a in prd.assumptions),
            project=prd.project_name,
            requester=requester,
            kind=IntentKind.BUILD,
        )

    def build_fix_objective(
        self,
        prd: ProductRequirements,
        failures: tuple[ReviewResult, ...],
        round_number: int,
        *,
        requester: str = "operator",
    ) -> Objective:
        """One fix item per failed review, carrying the real evidence."""
        if not failures:
            raise DeliveryPlanningError("no failed reviews to build a fix plan from")
        items = tuple(
            work_item_for(
                self._registry,
                self._roster.fixer_for(result.kind),
                f"fix-{result.kind.value}",
                f"Fix the failed {result.kind.value} review (round "
                f"{round_number}). Review summary: {result.summary}. "
                f"Evidence: {result.evidence or 'see review details'}. "
                f"Details: {result.details[:1500]}",
                risk=RiskLevel.MEDIUM,
            )
            for result in failures
        )
        return Objective(
            statement=(
                f"Fix round {round_number} for {prd.project_name}: resolve "
                + ", ".join(sorted(r.kind.value for r in failures))
                + " review failures"
            ),
            success_criteria=tuple(
                f"the {r.kind.value} review failure is addressed"
                for r in failures
            ),
            work_items=items,
            project=prd.project_name,
            requester=requester,
            kind=IntentKind.FIX,
        )

    # -- internals ----------------------------------------------------------

    def _validate_roster(self, design: ArchitectureDesign) -> None:
        problems: list[str] = []
        needed_ids = {
            self._roster.security, self._roster.testing,
            self._roster.documentation, self._roster.review,
        }
        for module in design.modules:
            try:
                needed_ids.add(self._roster.specialist_for(module.lane))
            except DeliveryPlanningError as exc:
                problems.append(str(exc))
        for specialist_id in sorted(needed_ids):
            try:
                self._registry.get(specialist_id)
            except KeyError:
                problems.append(
                    f"roster names unknown specialist {specialist_id!r}"
                )
        if problems:
            raise DeliveryPlanningError(
                "the delivery plan cannot be built: " + "; ".join(problems)
            )

    @staticmethod
    def _module_work_order(
        module: ModuleSpec, prd: ProductRequirements, design: ArchitectureDesign
    ) -> str:
        by_id = {
            r.req_id: r.statement
            for r in prd.product_requirements + prd.technical_requirements
        }
        covered = [
            f"{req_id}: {by_id[req_id]}" for req_id in module.covers if req_id in by_id
        ]
        parts = [
            f"Implement the {module.name!r} module of {design.project_name}: "
            f"{module.purpose}",
            "Requirements covered: " + ("; ".join(covered) or "none declared"),
        ]
        if module.lane is Lane.BACKEND and design.api_contracts:
            parts.append("API contracts: " + "; ".join(
                f"{e.method} {e.path} ({e.purpose})" for e in design.api_contracts
            ))
        if module.lane is Lane.DATABASE and design.database_schema:
            parts.append("Schema: " + "; ".join(
                f"{entity.name}({', '.join(entity.fields)})"
                for entity in design.database_schema
            ))
        if module.depends_on:
            parts.append(
                "Build on the outputs of: " + ", ".join(module.depends_on)
            )
        target_paths = [
            p for p in design.folder_structure if module.name in p
        ]
        if target_paths:
            parts.append("Target paths: " + ", ".join(target_paths))
        return " | ".join(parts)
