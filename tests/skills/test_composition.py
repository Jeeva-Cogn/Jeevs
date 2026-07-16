"""Skill composition: closures, ordering, conflicts, compatibility, and the
organization bridge."""

from pathlib import Path

import pytest
import yaml

from jeevs.organization import load_organization
from jeevs.skills import (
    REQUIRED_SECTIONS,
    CompositionError,
    SkillLibrary,
    composition_for_specialist,
    load_library,
)


@pytest.fixture(scope="module")
def library() -> SkillLibrary:
    return load_library()


def test_backend_composition_resolves_the_mission_example(library: SkillLibrary) -> None:
    composition = library.compose((
        "fastapi-service-scaffold", "sqlalchemy-data-access",
        "auth-flow-implementation", "test-suite-design",
    ))
    ordered = [p.skill_id for p in composition.ordered]
    # Transitive dependencies pulled in, each before its dependent.
    assert set(ordered) == {
        "api-contract-design", "configuration-management",
        "async-task-discipline", "fastapi-service-scaffold",
        "relational-schema-design", "sqlalchemy-data-access",
        "auth-flow-implementation", "test-suite-design",
    }
    assert ordered.index("api-contract-design") < ordered.index("fastapi-service-scaffold")
    assert ordered.index("fastapi-service-scaffold") < ordered.index("auth-flow-implementation")
    assert ordered.index("relational-schema-design") < ordered.index("sqlalchemy-data-access")
    # Compatibility intersected across members.
    assert composition.compatibility["python"] == ">=3.11.0"
    assert composition.compatibility["sqlalchemy"] == ">=2.0.0"


def test_flutter_composition(library: SkillLibrary) -> None:
    composition = library.compose((
        "riverpod-state-architecture", "flutter-rendering-optimization",
    ))
    assert composition.compatibility["flutter"] == ">=3.19.0"
    assert len(composition.ordered) == 2


def test_every_specialist_composition_is_valid(library: SkillLibrary) -> None:
    org = load_organization()
    for spec in org.specialists():
        if not spec.skills:
            continue
        composition = composition_for_specialist(library, org, spec.specialist_id)
        member_ids = {p.skill_id for p in composition.ordered}
        assert set(spec.skills) <= member_ids


def test_unknown_member_is_a_composition_error(library: SkillLibrary) -> None:
    with pytest.raises(CompositionError, match="unknown skill"):
        library.compose(("no-such-skill",))


def _synthetic_library(tmp_path: Path, metas: dict[str, dict]) -> SkillLibrary:
    body = "\n".join(
        f"## {s}\nContent referencing knowledge/standards (PY-1)."
        for s in REQUIRED_SECTIONS
    )
    for skill_id, meta_extra in metas.items():
        directory = tmp_path / skill_id
        directory.mkdir()
        (directory / "skill.yaml").write_text(yaml.safe_dump({
            "id": skill_id, "name": skill_id, "version": "1.0.0",
            "description": "d", "domain": "python",
            "task_class": "code_generation", "inputs": [],
            "produces": "p", "gate": "code-change",
        }))
        (directory / "library.yaml").write_text(yaml.safe_dump({
            "technologies": ["python"],
            "upgrade_notes": ["1.0.0: initial"],
            **meta_extra,
        }))
        (directory / "instructions.md").write_text(body)
    return SkillLibrary.load([tmp_path])


def test_declared_conflicts_refuse_composition(tmp_path: Path) -> None:
    lib = _synthetic_library(tmp_path, {
        "state-lib-a": {"conflicts_with": ["state-lib-b"]},
        "state-lib-b": {},
    })
    with pytest.raises(CompositionError, match="conflicts with"):
        lib.compose(("state-lib-a", "state-lib-b"))
    # Individually each is fine.
    assert len(lib.compose(("state-lib-a",)).ordered) == 1


def test_incompatible_technology_ranges_refuse_composition(tmp_path: Path) -> None:
    lib = _synthetic_library(tmp_path, {
        "old-stack": {"compatibility": {"python": "<3.0"}},
        "new-stack": {"compatibility": {"python": ">=3.11"}},
    })
    with pytest.raises(CompositionError, match="incompatible 'python'"):
        lib.compose(("old-stack", "new-stack"))


def test_deprecated_members_refuse_composition_with_upgrade_hint(tmp_path: Path) -> None:
    lib = _synthetic_library(tmp_path, {
        "legacy-way": {"status": "deprecated", "superseded_by": "new-way",
                       "upgrade_notes": ["1.0.0: initial", "deprecated: use new-way"]},
        "new-way": {},
    })
    with pytest.raises(CompositionError, match=r"legacy-way \(use new-way\)"):
        lib.compose(("legacy-way",))
    assert lib.upgrade_path("legacy-way")[-1] == "superseded by new-way"
    assert [p.skill_id for p in lib.deprecated()] == ["legacy-way"]
