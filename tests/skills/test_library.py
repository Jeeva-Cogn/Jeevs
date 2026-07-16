"""Skill library: loading, validation rules, discovery, and tracking."""

from pathlib import Path

import pytest
import yaml

from jeevs.organization import load_organization
from jeevs.skills import (
    REQUIRED_SECTIONS,
    SkillLibrary,
    SkillLibraryError,
    load_library,
    organization_coverage_problems,
    render_dependency_graph,
)


@pytest.fixture(scope="module")
def library() -> SkillLibrary:
    return load_library()


def test_library_loads_completely(library: SkillLibrary) -> None:
    packages = library.all()
    assert len(packages) == 38
    assert len(library.active()) == 38
    assert library.deprecated() == ()


def test_every_skill_has_all_canonical_sections(library: SkillLibrary) -> None:
    for package in library.all():
        for section in REQUIRED_SECTIONS:
            assert package.sections.get(section), (
                f"{package.skill_id} missing {section}"
            )


def test_standards_sections_reference_never_restate(library: SkillLibrary) -> None:
    import re

    reference = re.compile(r"\b[A-Z]{2,6}-\d{1,3}\b|knowledge/|docs/")
    for package in library.all():
        assert reference.search(package.sections["Standards"]), package.skill_id


def test_organization_coverage_is_complete(library: SkillLibrary) -> None:
    org = load_organization()
    assert organization_coverage_problems(library, org) == []
    required = {s for spec in org.specialists() for s in spec.skills}
    assert len(required) == 34  # the org-planned set, all present
    extras = {p.skill_id for p in library.all()} - required
    assert extras == {
        "git-workflow", "configuration-management",
        "redis-caching", "sqlalchemy-data-access",
    }


def test_discovery_by_technology_domain_and_class(library: SkillLibrary) -> None:
    postgres = {p.skill_id for p in library.find(technology="postgresql")}
    assert {"relational-schema-design", "query-optimization",
            "schema-migration", "database-operations",
            "retrieval-pipeline"} <= postgres
    flutter = {p.skill_id for p in library.find(domain="flutter")}
    assert "riverpod-state-architecture" in flutter
    review = {p.skill_id for p in library.find(task_class="code_review")}
    assert review == {"accessibility-audit", "static-analysis-policy",
                      "dependency-audit"}


def test_version_and_upgrade_tracking(library: SkillLibrary) -> None:
    assert library.version_of("fastapi-service-scaffold") == "1.0.0"
    notes = library.upgrade_path("fastapi-service-scaffold")
    assert notes and "1.0.0" in notes[0]


def _write_skill(root: Path, skill_id: str, *, body: str | None = None,
                 meta_extra: dict | None = None,
                 requires: list | None = None) -> None:
    directory = root / skill_id
    directory.mkdir(parents=True)
    manifest = {
        "id": skill_id, "name": skill_id, "version": "1.0.0",
        "description": "when to use", "domain": "python",
        "task_class": "code_generation",
        "inputs": [], "produces": "output", "gate": "code-change",
    }
    meta = {
        "technologies": ["python"],
        "requires": requires or [],
        "upgrade_notes": ["1.0.0: initial"],
        **(meta_extra or {}),
    }
    default_body = "\n".join(
        f"## {section}\nReal content per PY-1 and knowledge/ references."
        for section in REQUIRED_SECTIONS
    )
    (directory / "skill.yaml").write_text(yaml.safe_dump(manifest))
    (directory / "library.yaml").write_text(yaml.safe_dump(meta))
    (directory / "instructions.md").write_text(body or default_body)


def test_missing_section_fails_load(tmp_path: Path) -> None:
    _write_skill(tmp_path, "broken", body="## Purpose\nonly one section")
    with pytest.raises(SkillLibraryError, match="missing or empty section"):
        SkillLibrary.load([tmp_path])


def test_restated_standards_fail_load(tmp_path: Path) -> None:
    body = "\n".join(
        f"## {s}\nGeneric advice with no references at all."
        for s in REQUIRED_SECTIONS
    )
    _write_skill(tmp_path, "restater", body=body)
    with pytest.raises(SkillLibraryError, match="must reference shared rule ids"):
        SkillLibrary.load([tmp_path])


def test_unknown_dependency_fails_load(tmp_path: Path) -> None:
    _write_skill(tmp_path, "lonely",
                 requires=[{"skill": "ghost", "constraint": ">=1.0"}])
    with pytest.raises(SkillLibraryError, match="unknown dependency"):
        SkillLibrary.load([tmp_path])


def test_unsatisfied_constraint_fails_load(tmp_path: Path) -> None:
    _write_skill(tmp_path, "base")
    _write_skill(tmp_path, "demanding",
                 requires=[{"skill": "base", "constraint": ">=2.0"}])
    with pytest.raises(SkillLibraryError, match="not satisfied"):
        SkillLibrary.load([tmp_path])


def test_dependency_cycle_fails_load(tmp_path: Path) -> None:
    _write_skill(tmp_path, "alpha", requires=[{"skill": "bravo"}])
    _write_skill(tmp_path, "bravo", requires=[{"skill": "alpha"}])
    with pytest.raises(SkillLibraryError, match="cycle"):
        SkillLibrary.load([tmp_path])


def test_id_directory_mismatch_fails_load(tmp_path: Path) -> None:
    _write_skill(tmp_path, "impostor")
    manifest_path = tmp_path / "impostor" / "skill.yaml"
    data = yaml.safe_load(manifest_path.read_text())
    data["id"] = "someone-else"
    manifest_path.write_text(yaml.safe_dump(data))
    with pytest.raises(SkillLibraryError, match="does not match directory"):
        SkillLibrary.load([tmp_path])


def test_dependency_graph_document_matches_the_library(library: SkillLibrary) -> None:
    committed = Path("docs/architecture/skill-dependency-graph.md").read_text(
        encoding="utf-8"
    )
    assert committed == render_dependency_graph(library)
