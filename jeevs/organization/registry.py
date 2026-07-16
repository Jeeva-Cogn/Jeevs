"""Organization registry — the validated single source of truth.

The registry indexes the catalog and *proves* its integrity at construction:
every self-review rule from the organization design (unique ownership,
unique routing triggers, valid references, coverage, sane budgets) is an
executable check, and a catalog that violates any of them cannot be
instantiated. All matrices — plugin, skill, verification, collaboration,
escalation, activation — are derived views over the same specs, so they can
never drift from the source.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from jeevs.organization.model import (
    ENGINEERING_TASK_CLASSES,
    PLANNED_PLUGINS,
    PLANNED_SKILLS,
    REFERENCE_GATES,
    Department,
    Division,
    SpecialistSpec,
)
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind


class OrganizationIntegrityError(ValueError):
    """The catalog violates the organization's self-review rules.

    Carries every violation found, not just the first — an org redesign
    should see the whole problem set at once."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        joined = "\n  - ".join(problems)
        super().__init__(f"organization catalog failed validation:\n  - {joined}")


@dataclass(frozen=True, slots=True)
class Placement:
    """Where a specialist sits — also its escalation path upward."""

    division: Division
    department: Department

    @property
    def escalation_path(self) -> tuple[str, ...]:
        """department → division → prime → operator; fixed by structure."""
        return (self.department.department_id, self.division.division_id, "prime", "operator")


class OrganizationRegistry:
    """Validated index over the organization catalog."""

    def __init__(self, divisions: tuple[Division, ...]) -> None:
        self.divisions = divisions
        self._by_id: dict[str, SpecialistSpec] = {}
        self._placement: dict[str, Placement] = {}
        for division in divisions:
            for department in division.departments:
                for spec in department.specialists:
                    self._by_id[spec.specialist_id] = spec
                    self._placement[spec.specialist_id] = Placement(division, department)
        self._validate()

    # -- lookups -------------------------------------------------------------

    def specialists(self) -> tuple[SpecialistSpec, ...]:
        return tuple(self._by_id.values())

    def get(self, specialist_id: str) -> SpecialistSpec:
        try:
            return self._by_id[specialist_id]
        except KeyError:
            raise KeyError(f"unknown specialist {specialist_id!r}") from None

    def placement(self, specialist_id: str) -> Placement:
        return self._placement[specialist_id]

    def by_task_class(self, task_class: TaskClass) -> tuple[SpecialistSpec, ...]:
        return tuple(s for s in self._by_id.values() if s.task_class is task_class)

    def covered_task_classes(self) -> tuple[TaskClass, ...]:
        return tuple(sorted({s.task_class for s in self._by_id.values()}, key=lambda t: t.value))

    def find_by_trigger(
        self, text: str, task_class: TaskClass | None = None
    ) -> tuple[SpecialistSpec, ...]:
        """Specialists whose activation triggers appear in ``text``.

        Deterministic routing input: triggers are validated globally unique,
        so more than one match means the *text* named several specialists —
        callers must treat that as ambiguity, never pick one."""
        lowered = text.lower()
        matches = [
            spec
            for spec in self._by_id.values()
            if (task_class is None or spec.task_class is task_class)
            and any(trigger in lowered for trigger in spec.activation_triggers)
        ]
        return tuple(matches)

    # -- matrices (derived views; cannot drift from the specs) ----------------

    def plugin_matrix(self) -> dict[str, tuple[str, ...]]:
        """plugin id → specialists allowed to use it (the Phase 3 plugin

        requirements specification)."""
        matrix: dict[str, list[str]] = defaultdict(list)
        for spec in self._by_id.values():
            for plugin in spec.plugins:
                matrix[plugin].append(spec.specialist_id)
        return {plugin: tuple(ids) for plugin, ids in sorted(matrix.items())}

    def skill_matrix(self) -> dict[str, tuple[str, ...]]:
        """skill id → specialists requiring it (the Phase 3 skill backlog)."""
        matrix: dict[str, list[str]] = defaultdict(list)
        for spec in self._by_id.values():
            for skill in spec.skills:
                matrix[skill].append(spec.specialist_id)
        return {skill: tuple(ids) for skill, ids in sorted(matrix.items())}

    def verification_matrix(self) -> dict[str, dict[str, tuple[str, ...]]]:
        """Who owes which gates and which evidence kinds."""
        gates: dict[str, list[str]] = defaultdict(list)
        evidence: dict[str, list[str]] = defaultdict(list)
        for spec in self._by_id.values():
            for gate in spec.gates:
                gates[gate].append(spec.specialist_id)
            for kind in spec.evidence:
                evidence[kind.value].append(spec.specialist_id)
        return {
            "gates": {g: tuple(ids) for g, ids in sorted(gates.items())},
            "evidence": {k: tuple(ids) for k, ids in sorted(evidence.items())},
        }

    def collaboration_matrix(self) -> dict[str, tuple[str, ...]]:
        """specialist → the specialists it collaborates with (undirected

        union of declared collaboration and dependencies). Handoffs still go
        through Prime; this matrix is who must agree on shared boundaries."""
        matrix: dict[str, set[str]] = defaultdict(set)
        for spec in self._by_id.values():
            for other in (*spec.collaboration, *spec.dependencies):
                matrix[spec.specialist_id].add(other)
                matrix[other].add(spec.specialist_id)
        return {sid: tuple(sorted(others)) for sid, others in sorted(matrix.items())}

    def escalation_matrix(self) -> dict[str, tuple[str, ...]]:
        """specialist → structural escalation path (always ends at the

        operator; Prime is a relay, never the final authority)."""
        return {
            sid: self._placement[sid].escalation_path for sid in sorted(self._by_id)
        }

    def activation_matrix(self) -> dict[str, str]:
        """trigger phrase → specialist id (validated collision-free)."""
        return {
            trigger: spec.specialist_id
            for spec in self._by_id.values()
            for trigger in spec.activation_triggers
        }

    # -- self-review validation ------------------------------------------------

    def _validate(self) -> None:  # noqa: C901 - one rule per block, deliberately flat
        problems: list[str] = []
        specs = list(self._by_id.values())

        # Structure: unique division/department ids, no empty departments,
        # no specialist placed twice.
        division_ids = [d.division_id for d in self.divisions]
        if len(division_ids) != len(set(division_ids)):
            problems.append("duplicate division ids")
        department_ids = [
            dep.department_id for d in self.divisions for dep in d.departments
        ]
        if len(department_ids) != len(set(department_ids)):
            problems.append("duplicate department ids")
        placements = [
            s.specialist_id
            for d in self.divisions
            for dep in d.departments
            for s in dep.specialists
        ]
        if len(placements) != len(set(placements)):
            duplicated = sorted({p for p in placements if placements.count(p) > 1})
            problems.append(f"specialists placed more than once: {duplicated}")
        for division in self.divisions:
            for department in division.departments:
                if not department.specialists:
                    problems.append(f"empty department: {department.department_id}")

        # Ownership: exactly one responsibility each, none duplicated.
        ownerships: dict[str, str] = {}
        for spec in specs:
            key = " ".join(spec.ownership.lower().split())
            if key in ownerships:
                problems.append(
                    f"duplicate ownership between {ownerships[key]!r} and "
                    f"{spec.specialist_id!r}: {spec.ownership!r}"
                )
            ownerships[key] = spec.specialist_id

        # Routing: activation triggers globally unique and lowercase.
        triggers: dict[str, str] = {}
        for spec in specs:
            for trigger in spec.activation_triggers:
                if trigger != trigger.lower():
                    problems.append(f"{spec.specialist_id}: trigger not lowercase: {trigger!r}")
                if trigger in triggers:
                    problems.append(
                        f"trigger collision {trigger!r}: {triggers[trigger]} vs "
                        f"{spec.specialist_id}"
                    )
                triggers[trigger] = spec.specialist_id

        # References: collaboration/dependency ids exist; no self-reference;
        # plugins/skills/gates come from the planned/reference sets.
        for spec in specs:
            for ref in (*spec.collaboration, *spec.dependencies):
                if ref == spec.specialist_id:
                    problems.append(f"{spec.specialist_id}: references itself")
                elif ref not in self._by_id:
                    problems.append(f"{spec.specialist_id}: unknown reference {ref!r}")
            for plugin in spec.plugins:
                if plugin not in PLANNED_PLUGINS:
                    problems.append(f"{spec.specialist_id}: unplanned plugin {plugin!r}")
            for skill in spec.skills:
                if skill not in PLANNED_SKILLS:
                    problems.append(f"{spec.specialist_id}: unplanned skill {skill!r}")
            for gate in spec.gates:
                if gate not in REFERENCE_GATES:
                    problems.append(f"{spec.specialist_id}: unknown gate {gate!r}")

        # Completeness: no weak specialists — every load-bearing field filled.
        required_nonempty = (
            "mission", "ownership", "scope", "responsibilities", "inputs",
            "outputs", "activation_triggers", "evidence",
            "verification_requirements", "gates", "success_criteria",
            "failure_conditions",
        )
        for spec in specs:
            for field_name in required_nonempty:
                if not getattr(spec, field_name):
                    problems.append(f"{spec.specialist_id}: empty {field_name}")
            if not isinstance(spec.evidence, tuple) or not all(
                isinstance(kind, EvidenceKind) for kind in spec.evidence
            ):
                problems.append(f"{spec.specialist_id}: evidence must be EvidenceKind values")

        # Budgets: sane and internally consistent.
        for spec in specs:
            if spec.context_budget <= 0 or spec.token_budget <= spec.context_budget:
                problems.append(
                    f"{spec.specialist_id}: token budget {spec.token_budget} must "
                    f"exceed context budget {spec.context_budget}"
                )

        # Coverage: every engineering task class has at least one specialist.
        covered = {s.task_class for s in specs}
        for task_class in ENGINEERING_TASK_CLASSES:
            if task_class not in covered:
                problems.append(f"no specialist covers task class {task_class.value}")

        if problems:
            raise OrganizationIntegrityError(problems)


def load_organization() -> OrganizationRegistry:
    """Build and validate the canonical registry from the catalog."""
    from jeevs.organization.catalog import ORGANIZATION

    return OrganizationRegistry(ORGANIZATION)
