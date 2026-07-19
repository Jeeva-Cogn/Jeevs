"""Architecture mode — the reviewed design between the PRD and the plan.

An :class:`Architect` turns a PRD into an :class:`ArchitectureDesign`:
system design narrative, modules (with the requirement ids each covers),
API contracts, database schema, folder structure, and a deployment plan.
Two implementations behind the protocol, mirroring the requirements engine:

- :class:`ConventionArchitect` — the deterministic floor. It derives a
  conventional layered architecture (domain, storage, api, web) from the
  PRD by documented convention, labels the derivation as an assumption in
  the design notes, and covers every requirement explicitly. Conventions
  are declared transformations of declared input — not fabrication.
- :class:`CognitiveArchitect` — model-backed through the frozen cognition
  seam, parsed strictly; output that does not match the schema raises
  :class:`ArchitectureError`.

Prime reviews before implementation: :class:`ArchitectureReviewer` runs
deterministic checks (requirement coverage, dependency integrity, folder
completeness, schema/API presence where modules demand them) and returns
findings. Blocking findings send the design back to the architect with the
findings as feedback; an architecture that cannot pass review is an honest
delivery failure, never a silent pass-through.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from jeevs.agents import CognitionProvider, CognitionRequest
from jeevs.delivery.requirements import (
    ProductRequirements,
    RequirementsError,
    _parse_json_object,
)
from jeevs.quality import Severity


class ArchitectureError(RuntimeError):
    """The architect could not produce a well-formed design (and said so)."""


class Lane(StrEnum):
    """The engineering discipline a module belongs to — the planner maps
    lanes to specialists in the organization catalog."""

    BACKEND = "backend"
    FRONTEND = "frontend"
    DATABASE = "database"
    INFRASTRUCTURE = "infrastructure"


@dataclass(frozen=True, slots=True)
class ModuleSpec:
    """One module of the system: what it is for, where it sits, and which
    requirements it covers (by PRD requirement id)."""

    name: str
    purpose: str
    lane: Lane
    depends_on: tuple[str, ...] = ()
    covers: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "purpose": self.purpose,
                "lane": self.lane.value, "depends_on": list(self.depends_on),
                "covers": list(self.covers)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModuleSpec:
        return cls(
            name=str(data["name"]), purpose=str(data["purpose"]),
            lane=Lane(str(data["lane"])),
            depends_on=tuple(str(d) for d in data.get("depends_on", [])),
            covers=tuple(str(c) for c in data.get("covers", [])),
        )


@dataclass(frozen=True, slots=True)
class ApiEndpoint:
    method: str
    path: str
    purpose: str

    def as_dict(self) -> dict[str, str]:
        return {"method": self.method, "path": self.path, "purpose": self.purpose}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApiEndpoint:
        return cls(method=str(data["method"]).upper(), path=str(data["path"]),
                   purpose=str(data.get("purpose", "")))


@dataclass(frozen=True, slots=True)
class EntitySpec:
    """One persisted entity with its fields ("name: type — note")."""

    name: str
    fields: tuple[str, ...]
    notes: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "fields": list(self.fields), "notes": self.notes}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EntitySpec:
        return cls(name=str(data["name"]),
                   fields=tuple(str(f) for f in data.get("fields", [])),
                   notes=str(data.get("notes", "")))


@dataclass(frozen=True, slots=True)
class ArchitectureDesign:
    """The complete design the planner compiles into specialist work."""

    project_name: str
    system_design: str
    modules: tuple[ModuleSpec, ...]
    api_contracts: tuple[ApiEndpoint, ...] = ()
    database_schema: tuple[EntitySpec, ...] = ()
    folder_structure: tuple[str, ...] = ()
    deployment_plan: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def module_names(self) -> tuple[str, ...]:
        return tuple(m.name for m in self.modules)

    def module_diagram(self) -> str:
        """The module diagram as mermaid, generated from the declared
        modules — the diagram can never disagree with the design."""
        lines = ["graph TD"]
        for module in self.modules:
            lines.append(f'    {module.name}["{module.name} ({module.lane.value})"]')
        for module in self.modules:
            lines.extend(
                f"    {module.name} --> {dep}" for dep in module.depends_on
            )
        return "\n".join(lines)

    def as_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "system_design": self.system_design,
            "modules": [m.as_dict() for m in self.modules],
            "api_contracts": [e.as_dict() for e in self.api_contracts],
            "database_schema": [e.as_dict() for e in self.database_schema],
            "folder_structure": list(self.folder_structure),
            "deployment_plan": list(self.deployment_plan),
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArchitectureDesign:
        return cls(
            project_name=str(data["project_name"]),
            system_design=str(data["system_design"]),
            modules=tuple(ModuleSpec.from_dict(m) for m in data.get("modules", [])),
            api_contracts=tuple(
                ApiEndpoint.from_dict(e) for e in data.get("api_contracts", [])
            ),
            database_schema=tuple(
                EntitySpec.from_dict(e) for e in data.get("database_schema", [])
            ),
            folder_structure=tuple(str(p) for p in data.get("folder_structure", [])),
            deployment_plan=tuple(str(s) for s in data.get("deployment_plan", [])),
            notes=tuple(str(n) for n in data.get("notes", [])),
        )


@dataclass(frozen=True, slots=True)
class ArchitectureOutcome:
    """Either a design or the questions that would produce one."""

    design: ArchitectureDesign | None = None
    clarifications: tuple[str, ...] = ()

    @property
    def clear(self) -> bool:
        return self.design is not None and not self.clarifications


class Architect(Protocol):
    """The design seam. ``feedback`` carries review findings on revision
    rounds; implementations must address them or fail honestly."""

    async def design(
        self, prd: ProductRequirements, feedback: tuple[str, ...] = ()
    ) -> ArchitectureOutcome: ...


# ---------------------------------------------------------------------------
# Prime's design review
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ReviewFinding:
    check: str
    severity: Severity
    message: str


@dataclass(frozen=True, slots=True)
class ArchitectureReview:
    findings: tuple[ReviewFinding, ...]

    @property
    def blocking(self) -> tuple[ReviewFinding, ...]:
        return tuple(f for f in self.findings if f.severity >= Severity.ERROR)

    @property
    def approved(self) -> bool:
        return not self.blocking

    def feedback(self) -> tuple[str, ...]:
        return tuple(f"{f.check}: {f.message}" for f in self.blocking)


class ArchitectureReviewer:
    """Prime's deterministic pre-implementation design review.

    Every check is mechanical over declared structure — the review can be
    re-run from the recorded design and always agrees with itself.
    """

    def review(
        self, design: ArchitectureDesign, prd: ProductRequirements
    ) -> ArchitectureReview:
        findings: list[ReviewFinding] = []
        add = findings.append

        if not design.modules:
            add(ReviewFinding("modules", Severity.ERROR, "the design declares no modules"))
        if not design.system_design.strip():
            add(ReviewFinding("system-design", Severity.ERROR,
                              "the system design narrative is empty"))

        names = [m.name for m in design.modules]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            add(ReviewFinding("modules", Severity.ERROR,
                              f"duplicate module names: {duplicates}"))
        known = set(names)
        for module in design.modules:
            unknown = sorted(set(module.depends_on) - known)
            if unknown:
                add(ReviewFinding(
                    "dependencies", Severity.ERROR,
                    f"module {module.name!r} depends on unknown modules {unknown}",
                ))
        if self._has_cycle(design.modules):
            add(ReviewFinding("dependencies", Severity.ERROR,
                              "the module dependency graph contains a cycle"))

        declared_ids = set(prd.requirement_ids())
        covered: set[str] = set()
        for module in design.modules:
            phantom = sorted(set(module.covers) - declared_ids)
            if phantom:
                add(ReviewFinding(
                    "coverage", Severity.ERROR,
                    f"module {module.name!r} claims to cover undeclared "
                    f"requirements {phantom}",
                ))
            covered.update(module.covers)
        uncovered = sorted(declared_ids - covered)
        if uncovered:
            add(ReviewFinding(
                "coverage", Severity.ERROR,
                f"requirements covered by no module: {uncovered}",
            ))

        if not design.folder_structure:
            add(ReviewFinding("folders", Severity.ERROR,
                              "the design declares no folder structure"))
        if not design.deployment_plan:
            add(ReviewFinding("deployment", Severity.ERROR,
                              "the design declares no deployment plan"))
        if any(m.lane is Lane.DATABASE for m in design.modules) and (
            not design.database_schema
        ):
            add(ReviewFinding(
                "schema", Severity.ERROR,
                "a database module exists but no database schema is declared",
            ))
        if any(m.lane is Lane.BACKEND for m in design.modules) and (
            not design.api_contracts
        ):
            add(ReviewFinding(
                "api", Severity.WARNING,
                "a backend module exists but no API contracts are declared",
            ))
        return ArchitectureReview(findings=tuple(findings))

    @staticmethod
    def _has_cycle(modules: tuple[ModuleSpec, ...]) -> bool:
        graph = {m.name: set(m.depends_on) for m in modules}
        seen: dict[str, int] = {}  # 1 = visiting, 2 = done

        def visit(node: str) -> bool:
            state = seen.get(node, 0)
            if state == 1:
                return True
            if state == 2:
                return False
            seen[node] = 1
            for dep in graph.get(node, ()):
                if dep in graph and visit(dep):
                    return True
            seen[node] = 2
            return False

        return any(visit(name) for name in graph)


# ---------------------------------------------------------------------------
# Architects
# ---------------------------------------------------------------------------

class ConventionArchitect:
    """Deterministic layered architecture derived by documented convention.

    Layout: ``domain`` (business logic; covers every product requirement),
    ``storage`` (persistence; one entity per obvious noun is *not*
    attempted — the schema holds a single documented store entity unless the
    PRD declares technical requirements naming entities), ``api`` (HTTP
    surface), and ``web`` (a minimal client). Technical requirements are
    covered by the layer their statement names, defaulting to ``api``.
    The derivation is recorded in ``notes`` so review and report readers
    see exactly which conventions were applied.
    """

    async def design(
        self, prd: ProductRequirements, feedback: tuple[str, ...] = ()
    ) -> ArchitectureOutcome:
        product_ids = tuple(r.req_id for r in prd.product_requirements)
        tech_by_layer: dict[str, list[str]] = {"domain": [], "storage": [],
                                               "api": [], "web": []}
        for req in prd.technical_requirements:
            text = req.statement.lower()
            if any(w in text for w in ("persist", "store", "database", "storage")):
                tech_by_layer["storage"].append(req.req_id)
            elif any(w in text for w in ("ui", "web", "frontend", "client", "page")):
                tech_by_layer["web"].append(req.req_id)
            elif any(w in text for w in ("api", "endpoint", "http", "rest")):
                tech_by_layer["api"].append(req.req_id)
            else:
                tech_by_layer["domain"].append(req.req_id)

        slug = prd.project_name.replace("-", "_") or "app"
        modules = (
            ModuleSpec(
                name="domain", lane=Lane.BACKEND,
                purpose="Business logic and invariants for: " + prd.summary,
                covers=product_ids + tuple(tech_by_layer["domain"]),
            ),
            ModuleSpec(
                name="storage", lane=Lane.DATABASE,
                purpose="Persistence for the domain model.",
                depends_on=("domain",),
                covers=tuple(tech_by_layer["storage"]),
            ),
            ModuleSpec(
                name="api", lane=Lane.BACKEND,
                purpose="HTTP API exposing the domain operations.",
                depends_on=("domain", "storage"),
                covers=tuple(tech_by_layer["api"]),
            ),
            ModuleSpec(
                name="web", lane=Lane.FRONTEND,
                purpose="Minimal web client over the API.",
                depends_on=("api",),
                covers=tuple(tech_by_layer["web"]),
            ),
        )
        design = ArchitectureDesign(
            project_name=prd.project_name,
            system_design=(
                f"{prd.summary}\n\nConventional layered architecture: a domain "
                "core with no IO, a storage layer persisting the domain model, "
                "an API layer exposing domain operations over HTTP, and a "
                "minimal web client consuming the API."
            ),
            modules=modules,
            api_contracts=(
                ApiEndpoint("GET", "/health", "liveness probe"),
                ApiEndpoint("GET", "/items", "list domain items"),
                ApiEndpoint("POST", "/items", "create a domain item"),
                ApiEndpoint("PATCH", "/items/{id}", "update a domain item"),
                ApiEndpoint("DELETE", "/items/{id}", "delete a domain item"),
            ),
            database_schema=(
                EntitySpec(
                    name="item",
                    fields=("id: str — unique identifier",
                            "payload: json — domain item fields",
                            "created_at: timestamp",
                            "updated_at: timestamp"),
                    notes="Generic store entity; refine per domain in revision.",
                ),
            ),
            folder_structure=(
                f"{slug}/domain.py", f"{slug}/storage.py", f"{slug}/api.py",
                f"{slug}/web/index.html", f"tests/test_{slug}.py", "README.md",
            ),
            deployment_plan=(
                "Package the application with its dependency manifest.",
                "Run the test suite; deployment proceeds only from a green build.",
                "Serve the API behind a process manager or container runtime.",
                "Serve the web client as static files from the same origin.",
            ),
            notes=(
                "Derived by ConventionArchitect: layered monolith convention "
                "applied to the PRD; endpoints and schema are conventional "
                "CRUD over one item entity.",
                *(f"Unaddressed review feedback carried into notes: {f}"
                  for f in feedback),
            ),
        )
        return ArchitectureOutcome(design=design)


_DESIGN_SCHEMA_INSTRUCTIONS = """\
You are the software architect for an autonomous engineering organization.
Produce a system design for the PRD below as STRICT JSON (no prose, no
markdown fences) matching exactly this shape:

{
  "system_design": "<narrative of the design and its key decisions>",
  "modules": [{"name": "<identifier>", "purpose": "...",
               "lane": "backend|frontend|database|infrastructure",
               "depends_on": ["<module name>"],
               "covers": ["<requirement id from the PRD>"]}],
  "api_contracts": [{"method": "GET", "path": "/...", "purpose": "..."}],
  "database_schema": [{"name": "<entity>", "fields": ["name: type — note"],
                       "notes": "..."}],
  "folder_structure": ["<relative file or directory path>", ...],
  "deployment_plan": ["<ordered step>", ...],
  "notes": ["<design decision or assumption>", ...]
}

Rules:
- Every requirement id in the PRD must appear in some module's "covers".
- "depends_on" may reference declared module names only; no cycles.
- If review feedback is provided in the inputs, address every item.
"""


class CognitiveArchitect:
    """Model-backed architect through the frozen cognition seam; output is
    parsed strictly and never patched into shape."""

    def __init__(self, cognition: CognitionProvider,
                 max_output_tokens: int = 6_000) -> None:
        self._cognition = cognition
        self._max_output_tokens = max_output_tokens

    async def design(
        self, prd: ProductRequirements, feedback: tuple[str, ...] = ()
    ) -> ArchitectureOutcome:
        response = await self._cognition.generate(CognitionRequest(
            purpose="architecture-design",
            method=_DESIGN_SCHEMA_INSTRUCTIONS,
            work_order=f"Design the system for: {prd.request_statement}",
            inputs={"prd": prd.as_dict(), "review_feedback": list(feedback)},
            max_output_tokens=self._max_output_tokens,
        ))
        try:
            data = _parse_json_object(response.content, "architecture design")
        except RequirementsError as exc:
            raise ArchitectureError(str(exc)) from exc
        try:
            design = ArchitectureDesign.from_dict(
                {**data, "project_name": prd.project_name}
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise ArchitectureError(
                f"model output did not match the design schema: {exc}"
            ) from exc
        return ArchitectureOutcome(design=design)


def render_design_markdown(design: ArchitectureDesign,
                           prd: ProductRequirements) -> str:
    """The architecture document, rendered from the recorded design only."""
    lines = [
        f"# Architecture — {design.project_name}",
        "",
        "## System design",
        "",
        design.system_design,
        "",
        "## Module diagram",
        "",
        "```mermaid",
        design.module_diagram(),
        "```",
        "",
        "## Modules",
        "",
        "| Module | Lane | Purpose | Depends on | Covers |",
        "|---|---|---|---|---|",
    ]
    for m in design.modules:
        lines.append(
            f"| {m.name} | {m.lane.value} | {m.purpose} "
            f"| {', '.join(m.depends_on) or '-'} | {', '.join(m.covers) or '-'} |"
        )
    if design.api_contracts:
        lines += ["", "## API contracts", "",
                  "| Method | Path | Purpose |", "|---|---|---|"]
        lines += [f"| {e.method} | {e.path} | {e.purpose} |"
                  for e in design.api_contracts]
    if design.database_schema:
        lines += ["", "## Database schema", ""]
        for entity in design.database_schema:
            lines.append(f"### {entity.name}")
            lines += [f"- {f}" for f in entity.fields]
            if entity.notes:
                lines.append(f"\n{entity.notes}")
            lines.append("")
    if design.folder_structure:
        lines += ["## Folder structure", "", "```"]
        lines += list(design.folder_structure)
        lines += ["```", ""]
    if design.deployment_plan:
        lines += ["## Deployment plan", ""]
        lines += [f"{i + 1}. {step}" for i, step in enumerate(design.deployment_plan)]
        lines.append("")
    if design.notes:
        lines += ["## Design notes", ""]
        lines += [f"- {note}" for note in design.notes]
        lines.append("")
    lines += ["## Requirements traceability", "",
              "| Requirement | Statement | Covered by |", "|---|---|---|"]
    coverage: dict[str, list[str]] = {}
    for module in design.modules:
        for req_id in module.covers:
            coverage.setdefault(req_id, []).append(module.name)
    for req in prd.product_requirements + prd.technical_requirements:
        lines.append(
            f"| {req.req_id} | {req.statement} "
            f"| {', '.join(coverage.get(req.req_id, [])) or 'UNCOVERED'} |"
        )
    return "\n".join(lines) + "\n"
