"""Knowledge sources — how organizational material enters the index.

Each ingestor turns one source type into cited, versioned documents in a
:class:`~jeevs.knowledge.platform.KnowledgeService`:

- Markdown trees (docs, ADRs, RFCs, design docs, meeting notes, changelogs,
  README files) — every ``.md``/``.markdown`` file, incrementally.
- Git repositories — through ContextPack's real packer
  (:func:`jeevs.contextpack.pack_repository`): the packed, redacted files
  become documents, so the same selection and secret-redaction rules apply
  to knowledge that apply to model context.
- Project workspaces and delivery artifacts — the PRD, design, reports, and
  deliverable documents a delivery recorded, attributed to the project.
- OpenAPI / Swagger specifications — endpoints and schemas as chunks.
- PDFs — honest seam: text extraction is injected; without an extractor the
  ingest raises :class:`UnsupportedSourceError` instead of pretending.

Every ingestor returns the real per-document outcomes (indexed / updated /
unchanged), so incremental behavior is observable, not assumed.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jeevs.contextpack import PackOptions, pack_repository
from jeevs.knowledge.platform import (
    IndexOutcome,
    KnowledgeService,
    SourceRef,
    UnsupportedSourceError,
)
from jeevs.knowledge.system import KnowledgeDomain

MARKDOWN_SUFFIXES = (".md", ".markdown")

# Suffix → domain hints for repository files (fallback: software engineering).
_CODE_DOMAINS: dict[str, KnowledgeDomain] = {
    ".py": KnowledgeDomain.PYTHON,
    ".dart": KnowledgeDomain.FLUTTER,
    ".kt": KnowledgeDomain.ANDROID,
    ".ts": KnowledgeDomain.WEB,
    ".tsx": KnowledgeDomain.WEB,
    ".js": KnowledgeDomain.WEB,
    ".html": KnowledgeDomain.WEB,
    ".css": KnowledgeDomain.WEB,
}


async def ingest_markdown_tree(
    service: KnowledgeService,
    root: Path,
    *,
    project: str = "",
    domain: KnowledgeDomain = KnowledgeDomain.SOFTWARE_ENGINEERING,
    authority: float = 0.7,
) -> list[IndexOutcome]:
    """Index every markdown file under ``root`` (ADRs, RFCs, design docs,
    meeting notes, changelogs, READMEs — anything deliberately written)."""
    root = Path(root)
    outcomes: list[IndexOutcome] = []
    for path in sorted(root.rglob("*")):
        if not (path.is_file() and path.suffix.lower() in MARKDOWN_SUFFIXES):
            continue
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        outcomes.append(await service.ingest(
            doc_id=rel,
            title=_title_from_markdown(text) or path.stem,
            text=text,
            source=SourceRef("markdown", str(path), project),
            domain=domain,
            authority=authority,
        ))
    return outcomes


async def ingest_repository(
    service: KnowledgeService,
    repo_root: Path,
    *,
    project: str = "",
    token_budget: int = 200_000,
    options: PackOptions | None = None,
) -> list[IndexOutcome]:
    """Index a repository through ContextPack's packer, inheriting its file
    selection and secret redaction. The code map becomes a document too, so
    "where is X handled?" questions can hit the repository structure."""
    repo_root = Path(repo_root)
    bundle = pack_repository(
        repo_root, options or PackOptions(token_budget=token_budget)
    )
    outcomes: list[IndexOutcome] = []
    for packed in bundle.files:
        suffix = Path(packed.path).suffix.lower()
        domain = (
            KnowledgeDomain.SOFTWARE_ENGINEERING
            if suffix in MARKDOWN_SUFFIXES
            else _CODE_DOMAINS.get(suffix, KnowledgeDomain.SOFTWARE_ENGINEERING)
        )
        outcomes.append(await service.ingest(
            doc_id=f"{repo_root.name}/{packed.path}",
            title=packed.path,
            text=packed.content,
            source=SourceRef("repository", f"{repo_root}::{packed.path}",
                             project),
            domain=domain,
            authority=0.6,
        ))
    if bundle.code_map:
        map_lines = [f"# {repo_root.name} code map", ""]
        for module in bundle.code_map:
            map_lines.append(f"## {module.path}")
            if module.symbols:
                map_lines.append("symbols: " + ", ".join(module.symbols))
            if module.imports:
                map_lines.append("imports: " + ", ".join(module.imports))
            map_lines.append("")
        outcomes.append(await service.ingest(
            doc_id=f"{repo_root.name}/__code_map__",
            title=f"{repo_root.name} code map",
            text="\n".join(map_lines),
            source=SourceRef("repository", f"{repo_root}::code-map", project),
            authority=0.6,
        ))
    return outcomes


async def ingest_workspace(
    service: KnowledgeService,
    workspace_root: Path,
    *,
    project: str = "",
) -> list[IndexOutcome]:
    """Index a delivery workspace: PRD, design, deliverable documents,
    engineering reports — the durable record of what was built and why."""
    workspace_root = Path(workspace_root)
    project = project or workspace_root.name
    outcomes: list[IndexOutcome] = []

    def ref(path: Path) -> SourceRef:
        return SourceRef("workspace", str(path), project)

    for name in ("README.md", "ARCHITECTURE.md", "API.md", "DEPLOYMENT.md",
                 "TEST_REPORT.md", "RELEASE_NOTES.md"):
        for candidate in (workspace_root / name, workspace_root / "src" / name):
            if candidate.exists():
                outcomes.append(await service.ingest(
                    doc_id=f"{project}/{name}",
                    title=f"{project} {name.removesuffix('.md')}",
                    text=candidate.read_text(encoding="utf-8"),
                    source=ref(candidate),
                    authority=0.8,
                ))
                break

    artifacts = workspace_root / "artifacts"
    if artifacts.is_dir():
        for path in sorted(artifacts.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(artifacts).as_posix()
            if path.suffix == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                text = _render_json_artifact(rel, data)
            elif path.suffix.lower() in MARKDOWN_SUFFIXES:
                text = path.read_text(encoding="utf-8", errors="replace")
            else:
                continue
            outcomes.append(await service.ingest(
                doc_id=f"{project}/artifacts/{rel}",
                title=f"{project} artifact {rel}",
                text=text,
                source=ref(path),
                authority=0.8,
            ))
    return outcomes


async def ingest_openapi(
    service: KnowledgeService,
    spec: dict[str, Any],
    *,
    doc_id: str,
    project: str = "",
    locator: str = "",
) -> IndexOutcome:
    """Index an OpenAPI/Swagger specification as endpoint documentation."""
    info = spec.get("info", {})
    lines = [f"# {info.get('title', doc_id)}",
             info.get("description", ""), ""]
    for path, operations in sorted(spec.get("paths", {}).items()):
        if not isinstance(operations, dict):
            continue
        for method, operation in sorted(operations.items()):
            if not isinstance(operation, dict):
                continue
            lines.append(f"## {method.upper()} {path}")
            summary = operation.get("summary") or operation.get(
                "operationId", "")
            if summary:
                lines.append(str(summary))
            if operation.get("description"):
                lines.append(str(operation["description"]))
            responses = operation.get("responses", {})
            if isinstance(responses, dict) and responses:
                lines.append("Responses: " + ", ".join(sorted(
                    str(code) for code in responses)))
            lines.append("")
    for name in sorted(spec.get("components", {}).get("schemas", {})):
        lines.append(f"Schema: {name}")
    return await service.ingest(
        doc_id=doc_id,
        title=str(info.get("title", doc_id)),
        text="\n".join(lines),
        source=SourceRef("openapi", locator or doc_id, project),
        domain=KnowledgeDomain.FASTAPI,
        authority=0.8,
    )


async def ingest_pdf(
    service: KnowledgeService,
    path: Path,
    *,
    extract_text: Callable[[Path], str] | None = None,
    project: str = "",
    domain: KnowledgeDomain = KnowledgeDomain.SOFTWARE_ENGINEERING,
) -> IndexOutcome:
    """Index a PDF **through an injected extractor**. Jeevs ships no PDF
    parser; without one the gap is named, never papered over."""
    if extract_text is None:
        raise UnsupportedSourceError(
            f"cannot ingest {path}: no PDF text extractor was provided "
            "(inject extract_text, e.g. a pypdf-backed callable)"
        )
    text = extract_text(Path(path))
    if not text.strip():
        raise UnsupportedSourceError(
            f"cannot ingest {path}: the extractor returned no text"
        )
    return await service.ingest(
        doc_id=Path(path).name,
        title=Path(path).stem,
        text=text,
        source=SourceRef("pdf", str(path), project),
        domain=domain,
    )


def _title_from_markdown(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None


def _render_json_artifact(name: str, data: Any) -> str:
    """A searchable flat rendering of a JSON artifact (PRD, design, plan)."""
    lines: list[str] = [f"# {name}"]

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{path}.{key}" if path else str(key))
        elif isinstance(value, list):
            for i, item in enumerate(value):
                walk(item, f"{path}[{i}]")
        else:
            lines.append(f"{path}: {value}")

    walk(data, "")
    return "\n".join(lines)
