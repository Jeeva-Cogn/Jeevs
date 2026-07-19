"""Skill library — loader, registry, and composition for skill packages.

Phase 3A of the skill system: the Phase 1 contract (``skill.yaml`` validated
by :class:`SkillManifest` + ``instructions.md``) is consumed exactly as
specified, unmodified. This module adds the library layer around it:

- ``library.yaml`` — a sidecar owned by this layer: technologies, skill
  dependencies with version constraints, prerequisites, a compatibility
  matrix, lifecycle status (reusing :class:`SkillState`), and upgrade notes.
- ``instructions.md`` — must contain the ten canonical sections; the
  Standards section must *reference* shared standards (rule ids or
  ``knowledge/`` paths), never restate them — the no-duplication rule is a
  validation, not a hope.
- :class:`SkillLibrary` — discovery, version tracking, dependency
  resolution, deprecation tracking, and :meth:`compose` (safe composition:
  transitive closure, dependency-ordered, conflict-checked, and
  technology-compatibility-checked).

Skills are knowledge packages: they contain no workflow logic, no
orchestration, no planning, and never execute anything — specialists use
them, Prime activates specialists, the OS governs execution.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from jeevs.config import JeevsConfig
from jeevs.skills.system import SkillManifest, SkillState

# The canonical section headings every instructions.md must carry, in order
# of appearance (order itself is not enforced; presence and content are).
REQUIRED_SECTIONS: tuple[str, ...] = (
    "Purpose",
    "Scope",
    "Standards",
    "Patterns",
    "Anti-patterns",
    "Templates",
    "Checklist",
    "Validation",
    "Review",
    "Failure modes",
)

# The Standards section must reference shared standards rather than restate
# them: a rule id (PY-8, API-7, MIG-3…) or a knowledge/docs path.
_STANDARDS_REFERENCE = re.compile(r"\b[A-Z]{2,6}-\d{1,3}\b|knowledge/|docs/")

_SECTION_HEADING = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)

_VERSION = re.compile(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?$")
_CONSTRAINT = re.compile(r"^(>=|<=|==|>|<)\s*(\d+(?:\.\d+){0,2})$")


class SkillLibraryError(ValueError):
    """The library failed validation; carries every problem found."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        joined = "\n  - ".join(problems)
        super().__init__(f"skill library failed validation:\n  - {joined}")


class CompositionError(ValueError):
    """The requested skill composition is unsafe (conflict, incompatibility,

    missing/deprecated member, or unresolvable dependency)."""


class SkillDependency(BaseModel):
    """A dependency on another skill, with a version constraint."""

    model_config = ConfigDict(extra="forbid")

    skill: str
    constraint: str = ">=1.0"


class LibraryMeta(BaseModel):
    """Schema of ``library.yaml`` — the skill-system sidecar."""

    model_config = ConfigDict(extra="forbid")

    technologies: list[str] = Field(min_length=1)
    requires: list[SkillDependency] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    # technology → version range this skill's guidance is written for.
    compatibility: dict[str, str] = Field(default_factory=dict)
    status: SkillState = SkillState.ACTIVE
    superseded_by: str | None = None
    conflicts_with: list[str] = Field(default_factory=list)
    upgrade_notes: list[str] = Field(min_length=1)


@dataclass(frozen=True, slots=True)
class SkillPackage:
    """One loaded skill: Phase 1 manifest + library sidecar + knowledge body."""

    manifest: SkillManifest
    meta: LibraryMeta
    body: str
    sections: dict[str, str]
    path: str

    @property
    def skill_id(self) -> str:
        return self.manifest.id

    @property
    def version(self) -> str:
        return self.manifest.version


@dataclass(frozen=True, slots=True)
class Composition:
    """A validated, safe combination of skills.

    ``ordered`` is the full transitive closure in dependency order (every
    skill after its dependencies) — the assembly order for a specialist's
    knowledge context."""

    requested: tuple[str, ...]
    ordered: tuple[SkillPackage, ...]
    technologies: tuple[str, ...]
    compatibility: dict[str, str]


def _parse_version(text: str) -> tuple[int, int, int]:
    match = _VERSION.match(text.strip())
    if not match:
        raise ValueError(f"invalid version {text!r}")
    major, minor, patch = match.groups()
    return int(major), int(minor or 0), int(patch or 0)


def _satisfies(version: str, constraint: str) -> bool:
    actual = _parse_version(version)
    for part in constraint.split(","):
        match = _CONSTRAINT.match(part.strip())
        if not match:
            raise ValueError(f"invalid constraint {part!r}")
        op, bound_text = match.groups()
        bound = _parse_version(bound_text)
        ok = {
            ">=": actual >= bound,
            "<=": actual <= bound,
            "==": actual == bound,
            ">": actual > bound,
            "<": actual < bound,
        }[op]
        if not ok:
            return False
    return True


def _merge_ranges(constraints: list[str]) -> str:
    """Intersect version-range strings; raises if unsatisfiable.

    Handles the constraint grammar above: the merged lower bound is the
    maximum of the lower bounds, the merged upper bound the minimum of the
    upper bounds, and the result must admit at least one version."""
    lower: tuple[tuple[int, int, int], bool] | None = None  # (bound, inclusive)
    upper: tuple[tuple[int, int, int], bool] | None = None
    pins: set[tuple[int, int, int]] = set()
    for constraint in constraints:
        for part in constraint.split(","):
            match = _CONSTRAINT.match(part.strip())
            if not match:
                raise ValueError(f"invalid constraint {part!r}")
            op, bound_text = match.groups()
            bound = _parse_version(bound_text)
            if op == "==":
                pins.add(bound)
            elif op in (">=", ">"):
                candidate = (bound, op == ">=")
                if lower is None or candidate[0] > lower[0] or (
                    candidate[0] == lower[0] and not candidate[1]
                ):
                    lower = candidate
            else:  # <=, <
                candidate = (bound, op == "<=")
                if upper is None or candidate[0] < upper[0] or (
                    candidate[0] == upper[0] and not candidate[1]
                ):
                    upper = candidate
    if len(pins) > 1:
        raise ValueError(f"contradictory pins: {sorted(pins)}")
    if pins:
        pin = next(iter(pins))
        if (lower and (pin < lower[0] or (pin == lower[0] and not lower[1]))) or (
            upper and (pin > upper[0] or (pin == upper[0] and not upper[1]))
        ):
            raise ValueError("pinned version falls outside the merged range")
        return f"=={'.'.join(map(str, pin))}"
    if lower and upper and (
        lower[0] > upper[0]
        or (lower[0] == upper[0] and not (lower[1] and upper[1]))
    ):
        raise ValueError("empty version range after intersection")
    parts = []
    if lower:
        parts.append((">=" if lower[1] else ">") + ".".join(map(str, lower[0])))
    if upper:
        parts.append(("<=" if upper[1] else "<") + ".".join(map(str, upper[0])))
    return ",".join(parts) if parts else ">=0.0.0"


def _split_sections(body: str) -> dict[str, str]:
    headings = list(_SECTION_HEADING.finditer(body))
    sections: dict[str, str] = {}
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        sections[match.group(1)] = body[match.end():end].strip()
    return sections


class SkillLibrary:
    """The validated skill registry: discovery, versions, dependencies,

    deprecation, and safe composition."""

    def __init__(self, packages: dict[str, SkillPackage]) -> None:
        self._packages = packages
        self._validate()

    # -- loading ---------------------------------------------------------------

    @classmethod
    def load(cls, roots: list[Path]) -> SkillLibrary:
        packages: dict[str, SkillPackage] = {}
        problems: list[str] = []
        for root in roots:
            if not root.exists():
                continue
            for manifest_path in sorted(root.glob("*/skill.yaml")):
                directory = manifest_path.parent
                try:
                    packages[directory.name] = cls._load_one(directory)
                except (ValidationError, ValueError, OSError) as exc:
                    problems.append(f"{directory.name}: {exc}")
        if problems:
            raise SkillLibraryError(problems)
        return cls(packages)

    @staticmethod
    def _load_one(directory: Path) -> SkillPackage:
        manifest = SkillManifest.model_validate(
            yaml.safe_load((directory / "skill.yaml").read_text(encoding="utf-8"))
        )
        if manifest.id != directory.name:
            raise ValueError(
                f"manifest id {manifest.id!r} does not match directory name"
            )
        meta = LibraryMeta.model_validate(
            yaml.safe_load((directory / "library.yaml").read_text(encoding="utf-8"))
        )
        body = (directory / manifest.instructions_file).read_text(encoding="utf-8")
        return SkillPackage(
            manifest=manifest,
            meta=meta,
            body=body,
            sections=_split_sections(body),
            path=str(directory),
        )

    # -- validation --------------------------------------------------------------

    def _validate(self) -> None:
        problems: list[str] = []
        for skill_id, package in self._packages.items():
            # Knowledge shape: every canonical section present and substantive.
            for section in REQUIRED_SECTIONS:
                content = package.sections.get(section, "")
                if not content:
                    problems.append(f"{skill_id}: missing or empty section {section!r}")
            standards = package.sections.get("Standards", "")
            if standards and not _STANDARDS_REFERENCE.search(standards):
                problems.append(
                    f"{skill_id}: Standards section must reference shared rule ids "
                    "or knowledge/docs paths, not restate guidance"
                )
            # Dependency integrity: known, satisfiable, not deprecated.
            for dependency in package.meta.requires:
                target = self._packages.get(dependency.skill)
                if target is None:
                    problems.append(f"{skill_id}: unknown dependency {dependency.skill!r}")
                    continue
                try:
                    if not _satisfies(target.version, dependency.constraint):
                        problems.append(
                            f"{skill_id}: dependency {dependency.skill} "
                            f"{dependency.constraint} not satisfied by "
                            f"{target.version}"
                        )
                except ValueError as exc:
                    problems.append(f"{skill_id}: {exc}")
            # Lifecycle coherence.
            if package.meta.status is SkillState.DEPRECATED and not (
                package.meta.superseded_by or package.meta.upgrade_notes
            ):
                problems.append(f"{skill_id}: deprecated without successor or notes")
            if package.meta.superseded_by and (
                package.meta.superseded_by not in self._packages
            ):
                problems.append(
                    f"{skill_id}: superseded_by unknown skill "
                    f"{package.meta.superseded_by!r}"
                )
            for conflict in package.meta.conflicts_with:
                if conflict == skill_id:
                    problems.append(f"{skill_id}: conflicts with itself")
            # Compatibility keys must be declared technologies.
            tech_names = {t.split(">=")[0].split("==")[0].strip()
                          for t in package.meta.technologies}
            for tech in package.meta.compatibility:
                if tech not in tech_names:
                    problems.append(
                        f"{skill_id}: compatibility key {tech!r} not in technologies"
                    )
        problems.extend(self._find_cycles())
        if problems:
            raise SkillLibraryError(problems)

    def _find_cycles(self) -> list[str]:
        remaining = {
            sid: {d.skill for d in p.meta.requires if d.skill in self._packages}
            for sid, p in self._packages.items()
        }
        while True:
            ready = [sid for sid, deps in remaining.items() if not deps]
            if not ready:
                break
            for sid in ready:
                del remaining[sid]
                for deps in remaining.values():
                    deps.discard(sid)
        if remaining:
            return [f"dependency cycle among: {sorted(remaining)}"]
        return []

    # -- discovery and tracking ---------------------------------------------------

    def all(self) -> tuple[SkillPackage, ...]:
        return tuple(self._packages[sid] for sid in sorted(self._packages))

    def get(self, skill_id: str) -> SkillPackage:
        try:
            return self._packages[skill_id]
        except KeyError:
            raise KeyError(f"unknown skill {skill_id!r}") from None

    def active(self) -> tuple[SkillPackage, ...]:
        return tuple(p for p in self.all() if p.meta.status is SkillState.ACTIVE)

    def deprecated(self) -> tuple[SkillPackage, ...]:
        return tuple(p for p in self.all() if p.meta.status is SkillState.DEPRECATED)

    def version_of(self, skill_id: str) -> str:
        return self.get(skill_id).version

    def upgrade_path(self, skill_id: str) -> tuple[str, ...]:
        """The skill's recorded upgrade notes; for a deprecated skill this

        ends with a pointer to its successor."""
        package = self.get(skill_id)
        notes = tuple(package.meta.upgrade_notes)
        if package.meta.superseded_by:
            notes += (f"superseded by {package.meta.superseded_by}",)
        return notes

    def find(
        self,
        *,
        technology: str | None = None,
        domain: str | None = None,
        task_class: str | None = None,
    ) -> tuple[SkillPackage, ...]:
        results = []
        for package in self.active():
            if technology is not None and not any(
                t == technology or t.startswith(f"{technology}>=")
                or t.startswith(f"{technology}==")
                for t in package.meta.technologies
            ):
                continue
            if domain is not None and package.manifest.domain.value != domain:
                continue
            if task_class is not None and package.manifest.task_class.value != task_class:
                continue
            results.append(package)
        return tuple(results)

    def dependency_graph(self) -> dict[str, tuple[str, ...]]:
        return {
            sid: tuple(sorted(d.skill for d in self._packages[sid].meta.requires))
            for sid in sorted(self._packages)
        }

    # -- composition ---------------------------------------------------------------

    def resolve(self, skill_ids: tuple[str, ...]) -> tuple[SkillPackage, ...]:
        """Transitive closure of ``skill_ids`` in dependency order."""
        ordered: list[SkillPackage] = []
        seen: set[str] = set()

        def visit(skill_id: str, chain: tuple[str, ...]) -> None:
            if skill_id in seen:
                return
            if skill_id in chain:
                raise CompositionError(f"dependency cycle at {skill_id!r}")
            package = self.get(skill_id)
            for dependency in package.meta.requires:
                visit(dependency.skill, (*chain, skill_id))
            seen.add(skill_id)
            ordered.append(package)

        for skill_id in skill_ids:
            visit(skill_id, ())
        return tuple(ordered)

    def compose(self, skill_ids: tuple[str, ...]) -> Composition:
        """Validate and build a safe composition of skills.

        Refuses deprecated members, declared conflicts anywhere in the
        closure, and technology-version incompatibilities."""
        try:
            ordered = self.resolve(skill_ids)
        except KeyError as exc:
            raise CompositionError(str(exc)) from exc

        deprecated = [p.skill_id for p in ordered if p.meta.status is SkillState.DEPRECATED]
        if deprecated:
            hints = ", ".join(
                f"{sid} (use {self.get(sid).meta.superseded_by})"
                if self.get(sid).meta.superseded_by else sid
                for sid in deprecated
            )
            raise CompositionError(f"composition includes deprecated skills: {hints}")

        members = {p.skill_id for p in ordered}
        for package in ordered:
            clashes = members & set(package.meta.conflicts_with)
            if clashes:
                raise CompositionError(
                    f"{package.skill_id} conflicts with {sorted(clashes)}"
                )

        merged: dict[str, str] = {}
        by_tech: dict[str, list[str]] = {}
        for package in ordered:
            for tech, constraint in package.meta.compatibility.items():
                by_tech.setdefault(tech, []).append(constraint)
        for tech, constraints in sorted(by_tech.items()):
            try:
                merged[tech] = _merge_ranges(constraints)
            except ValueError as exc:
                raise CompositionError(
                    f"incompatible {tech!r} requirements across the composition: {exc}"
                ) from exc

        technologies = tuple(
            sorted({t for p in ordered for t in p.meta.technologies})
        )
        return Composition(
            requested=tuple(skill_ids),
            ordered=ordered,
            technologies=technologies,
            compatibility=merged,
        )


# -- integration with the existing architecture ------------------------------------


def load_library(config: JeevsConfig | None = None) -> SkillLibrary:
    """Load from the configured skill roots (``extensions.skill_dirs``)."""
    from jeevs.config import load_config

    cfg = config or load_config()
    return SkillLibrary.load([Path(p) for p in cfg.extensions.skill_dirs])


def organization_coverage_problems(library: SkillLibrary, org_registry) -> list[str]:
    """Every skill the Engineering Organization requires must exist, active,

    in the library. Returns the gaps (empty = fully covered)."""
    problems = []
    active_ids = {p.skill_id for p in library.active()}
    for spec in org_registry.specialists():
        for skill_id in spec.skills:
            if skill_id not in active_ids:
                problems.append(
                    f"specialist {spec.specialist_id} requires skill "
                    f"{skill_id!r} which is not active in the library"
                )
    return problems


def composition_for_specialist(
    library: SkillLibrary, org_registry, specialist_id: str
) -> Composition:
    """The validated skill composition a specialist inherits — its declared

    skills plus their transitive dependencies, conflict- and
    compatibility-checked."""
    spec = org_registry.get(specialist_id)
    return library.compose(tuple(spec.skills))


def render_dependency_graph(library: SkillLibrary) -> str:
    """Mermaid dependency graph, rendered from the loaded library.

    Regenerate the committed document with::

        python -m jeevs.skills.library > docs/architecture/skill-dependency-graph.md
    """
    lines = [
        "<!-- GENERATED FILE — do not edit by hand.",
        "     Source of truth: skills/*/library.yaml",
        "     Regenerate: python -m jeevs.skills.library "
        "> docs/architecture/skill-dependency-graph.md -->",
        "",
        "# Skill Dependency Graph",
        "",
        f"{len(library.all())} skills; edges point from a skill to what it requires.",
        "Skills without edges are standalone (composable with anything).",
        "",
        "```mermaid",
        "flowchart LR",
    ]
    graph = library.dependency_graph()
    for skill_id, requires in graph.items():
        node = skill_id.replace("-", "_")
        for target in requires:
            lines.append(f"    {node}[{skill_id}] --> {target.replace('-', '_')}[{target}]")
    standalone = [sid for sid, requires in graph.items() if not requires
                  and not any(sid in r for r in graph.values())]
    for skill_id in standalone:
        lines.append(f"    {skill_id.replace('-', '_')}[{skill_id}]")
    lines += ["```", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    print(render_dependency_graph(load_library()), end="")
