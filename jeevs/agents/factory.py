"""Implementation factory — wiring the organization to its behaviors.

``build_implementations`` validates the whole assembly (procedure coverage,
skill compositions, capability provisioning) and registers one constructor-
injected :class:`SpecialistExecutor` factory per specialist into the
organization's existing ``ImplementationRegistry`` — the Phase 2.5 seam,
used exactly as designed, unmodified.
"""

from __future__ import annotations

from jeevs.agents.base import SpecialistExecutor
from jeevs.agents.capabilities import CapabilityKit
from jeevs.agents.cognition import CognitionProvider
from jeevs.agents.procedures import PROCEDURES
from jeevs.organization import ImplementationRegistry, OrganizationRegistry
from jeevs.skills import Composition, SkillLibrary


class AssemblyError(ValueError):
    """The organization, procedures, skills, and capabilities do not form a

    complete, consistent implementation set; carries every problem found."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        joined = "\n  - ".join(problems)
        super().__init__(f"specialist assembly failed validation:\n  - {joined}")


def validate_assembly(
    org: OrganizationRegistry,
    library: SkillLibrary,
    kit: CapabilityKit,
) -> dict[str, Composition]:
    """Prove the assembly is complete before building anything.

    Returns each specialist's resolved skill composition (computed once,
    shared by its executor factory)."""
    problems: list[str] = []
    compositions: dict[str, Composition] = {}
    specs = org.specialists()

    implemented = set(PROCEDURES)
    declared = {spec.specialist_id for spec in specs}
    for missing in sorted(declared - implemented):
        problems.append(f"no procedure implemented for specialist {missing!r}")
    for orphan in sorted(implemented - declared):
        problems.append(f"procedure {orphan!r} implements no declared specialist")

    for spec in specs:
        if spec.specialist_id not in implemented:
            continue
        try:
            compositions[spec.specialist_id] = library.compose(tuple(spec.skills))
        except Exception as exc:
            problems.append(f"{spec.specialist_id}: skill composition failed: {exc}")
        for plugin_id in spec.plugins:
            if not kit.provides(plugin_id):
                problems.append(
                    f"{spec.specialist_id}: capability {plugin_id!r} not provided"
                )

    if problems:
        raise AssemblyError(problems)
    return compositions


def build_implementations(
    org: OrganizationRegistry,
    library: SkillLibrary,
    kit: CapabilityKit,
    cognition: CognitionProvider,
    registry: ImplementationRegistry | None = None,
) -> ImplementationRegistry:
    """Validate the assembly and register every specialist's factory."""
    compositions = validate_assembly(org, library, kit)
    registry = registry or ImplementationRegistry()
    for spec in org.specialists():
        composition = compositions[spec.specialist_id]
        procedure_cls = PROCEDURES[spec.specialist_id]

        def factory(spec=spec, composition=composition,
                    procedure_cls=procedure_cls):
            return SpecialistExecutor(
                spec=spec,
                composition=composition,
                kit=kit,
                cognition=cognition,
                procedure=procedure_cls(),
            )

        registry.register(spec.specialist_id, lambda _spec, f=factory: f())
    return registry
