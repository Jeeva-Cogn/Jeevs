"""Organization registry: the self-review rules, executable and exercised."""

import pytest

from jeevs.organization import (
    ENGINEERING_TASK_CLASSES,
    PLANNED_PLUGINS,
    PLANNED_SKILLS,
    REFERENCE_GATES,
    Department,
    Division,
    OrganizationIntegrityError,
    OrganizationRegistry,
    load_organization,
)
from jeevs.organization.model import specialist
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind


@pytest.fixture(scope="module")
def registry() -> OrganizationRegistry:
    return load_organization()


def test_organization_shape(registry: OrganizationRegistry) -> None:
    specs = registry.specialists()
    assert 30 <= len(specs) <= 35
    assert len(registry.divisions) == 6
    assert sum(len(d.departments) for d in registry.divisions) == 14


def test_every_engineering_task_class_is_covered(registry: OrganizationRegistry) -> None:
    covered = set(registry.covered_task_classes())
    assert set(ENGINEERING_TASK_CLASSES) <= covered


def test_ownership_is_singular_and_unique(registry: OrganizationRegistry) -> None:
    ownerships = [s.ownership.lower() for s in registry.specialists()]
    assert len(ownerships) == len(set(ownerships))
    # One responsibility: a single sentence, no enumerating conjunction chains.
    for spec in registry.specialists():
        assert spec.ownership.count(".") <= 1


def test_activation_triggers_are_collision_free(registry: OrganizationRegistry) -> None:
    matrix = registry.activation_matrix()
    all_triggers = [
        t for s in registry.specialists() for t in s.activation_triggers
    ]
    assert len(all_triggers) == len(set(all_triggers)) == len(matrix)


def test_matrices_reference_only_known_entities(registry: OrganizationRegistry) -> None:
    known = {s.specialist_id for s in registry.specialists()}
    assert set(registry.plugin_matrix()) <= set(PLANNED_PLUGINS)
    assert set(registry.skill_matrix()) <= set(PLANNED_SKILLS)
    verification = registry.verification_matrix()
    assert set(verification["gates"]) <= set(REFERENCE_GATES)
    for members in registry.collaboration_matrix().values():
        assert set(members) <= known
    for path in registry.escalation_matrix().values():
        assert path[-2:] == ("prime", "operator")


def test_budgets_are_consistent(registry: OrganizationRegistry) -> None:
    for spec in registry.specialists():
        assert 0 < spec.context_budget < spec.token_budget


def _tiny_org(*, trigger: str = "unique phrase", ownership: str = "Something.") -> Division:
    spec = specialist(
        specialist_id="solo",
        name="Solo",
        mission="m",
        ownership=ownership,
        scope=("s",),
        responsibilities=("r",),
        inputs=("i",),
        outputs=("o",),
        activation_triggers=(trigger,),
        task_class=TaskClass.CODE_GENERATION,
        plugins=("git-tools",),
        skills=(),
        evidence=(EvidenceKind.COMMAND,),
        verification_requirements=("v",),
        gates=("code-change",),
        success_criteria=("sc",),
        failure_conditions=("fc",),
    )
    return Division(
        division_id="d", name="D", mission="m",
        departments=(Department(department_id="dep", name="Dep", mission="m",
                                specialists=(spec,)),),
    )


def test_validation_rejects_trigger_collisions() -> None:
    a = _tiny_org()
    b = _tiny_org(ownership="Something else.")
    b = Division(division_id="d2", name="D2", mission="m",
                 departments=(Department(department_id="dep2", name="Dep2", mission="m",
                                         specialists=b.departments[0].specialists),))
    with pytest.raises(OrganizationIntegrityError, match="placed more than once|trigger collision"):
        OrganizationRegistry((a, b))


def test_validation_rejects_unknown_references() -> None:
    div = _tiny_org()
    spec = div.departments[0].specialists[0]
    broken = specialist(
        **{
            **{f: getattr(spec, f) for f in (
                "specialist_id", "name", "mission", "ownership", "scope",
                "responsibilities", "inputs", "outputs", "task_class",
                "plugins", "skills", "evidence", "verification_requirements",
                "gates", "success_criteria", "failure_conditions",
            )},
            "activation_triggers": ("another phrase",),
            "dependencies": ("ghost-specialist",),
        }
    )
    bad = Division(division_id="d", name="D", mission="m",
                   departments=(Department(department_id="dep", name="Dep", mission="m",
                                           specialists=(broken,)),))
    with pytest.raises(OrganizationIntegrityError, match="unknown reference"):
        OrganizationRegistry((bad,))


def test_validation_lists_every_problem_at_once() -> None:
    div = _tiny_org()
    spec = div.departments[0].specialists[0]
    broken = specialist(
        **{
            **{f: getattr(spec, f) for f in (
                "specialist_id", "name", "mission", "ownership", "scope",
                "responsibilities", "inputs", "outputs", "task_class",
                "skills", "evidence", "verification_requirements",
                "success_criteria",
            )},
            "activation_triggers": ("Another Phrase",),  # not lowercase
            "plugins": ("no-such-plugin",),
            "gates": ("no-such-gate",),
            "failure_conditions": (),                     # empty required field
        }
    )
    bad = Division(division_id="d", name="D", mission="m",
                   departments=(Department(department_id="dep", name="Dep", mission="m",
                                           specialists=(broken,)),))
    with pytest.raises(OrganizationIntegrityError) as excinfo:
        OrganizationRegistry((bad,))
    assert len(excinfo.value.problems) >= 4
