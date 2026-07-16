"""Skill system — versioned, reusable procedures.

Public contract: :class:`SkillManifest`, :class:`SkillInput`,
:class:`SkillState`, :class:`SkillRecord` (Phase 1, unchanged), plus the
Phase 3A library layer: :class:`SkillLibrary`, :class:`SkillPackage`,
:class:`Composition`, and the loading/composition helpers.
See ``docs/subsystems/skill-system.md`` and
``docs/architecture/skill-library.md`` for the full design.
"""

from jeevs.skills.library import (
    REQUIRED_SECTIONS,
    Composition,
    CompositionError,
    LibraryMeta,
    SkillDependency,
    SkillLibrary,
    SkillLibraryError,
    SkillPackage,
    composition_for_specialist,
    load_library,
    organization_coverage_problems,
    render_dependency_graph,
)
from jeevs.skills.system import SkillInput, SkillManifest, SkillRecord, SkillState

__all__ = [
    "REQUIRED_SECTIONS",
    "Composition",
    "CompositionError",
    "LibraryMeta",
    "SkillDependency",
    "SkillInput",
    "SkillLibrary",
    "SkillLibraryError",
    "SkillManifest",
    "SkillPackage",
    "SkillRecord",
    "SkillState",
    "composition_for_specialist",
    "load_library",
    "organization_coverage_problems",
    "render_dependency_graph",
]
