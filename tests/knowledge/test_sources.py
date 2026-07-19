"""Knowledge sources: markdown trees, repositories via ContextPack,
workspaces/delivery artifacts, OpenAPI, and the honest PDF seam."""

from pathlib import Path

import pytest

from jeevs.delivery import ProjectWorkspace
from jeevs.knowledge import (
    KnowledgeService,
    UnsupportedSourceError,
    ingest_markdown_tree,
    ingest_openapi,
    ingest_pdf,
    ingest_repository,
    ingest_workspace,
)


async def test_markdown_tree_is_incremental(tmp_path: Path) -> None:
    (tmp_path / "adr").mkdir()
    (tmp_path / "adr/0001.md").write_text("# ADR-0001\n\nUse Postgres.")
    (tmp_path / "notes.md").write_text("# Meeting\n\nDecided on Postgres.")
    (tmp_path / "ignore.txt").write_text("not markdown")

    service = KnowledgeService()
    first = await ingest_markdown_tree(service, tmp_path, project="p1")
    assert sorted(o.action for o in first) == ["indexed", "indexed"]

    (tmp_path / "notes.md").write_text("# Meeting\n\nDecided on Postgres. Amended.")
    second = await ingest_markdown_tree(service, tmp_path, project="p1")
    assert sorted(o.action for o in second) == ["unchanged", "updated"]

    hits = await service.search("postgres", project="p1")
    assert {c.doc_id for c in hits} >= {"adr/0001.md", "notes.md"}


async def test_repository_ingest_uses_contextpack(tmp_path: Path) -> None:
    repo = tmp_path / "svc"
    (repo / "svc").mkdir(parents=True)
    (repo / "README.md").write_text("# svc\n\nAuthentication uses OIDC.")
    (repo / "svc/auth.py").write_text(
        "def verify_token(token: str) -> bool:\n    return bool(token)\n"
    )
    (repo / "svc/secrets.py").write_text('API_KEY = "sk-abcdef1234567890abcdef"\n')

    service = KnowledgeService()
    outcomes = await ingest_repository(service, repo, project="svc")
    ids = {o.doc_id for o in outcomes}
    assert "svc/README.md" in ids
    assert "svc/svc/auth.py" in ids
    assert "svc/__code_map__" in ids

    # "Where is authentication handled?" resolves to the real file.
    answer = await service.answer("where is authentication handled",
                                  project="svc")
    assert answer.found
    docs = {p.doc_id for p in answer.passages}
    assert docs & {"svc/README.md", "svc/svc/auth.py"}

    # ContextPack's secret redaction applied on the way in.
    secret_hits = await service.search("sk-abcdef1234567890abcdef")
    assert not secret_hits


async def test_workspace_ingest_covers_delivery_artifacts(tmp_path: Path) -> None:
    workspace = ProjectWorkspace(tmp_path, "todo-app")
    workspace.write_source("README.md", "# todo-app\n\nA todo application.")
    (workspace.root / "ARCHITECTURE.md").write_text(
        "# Architecture\n\nLayered: domain, storage, api, web."
    )
    workspace.write_json_artifact("prd.json", {
        "summary": "A todo app", "acceptance_criteria": ["items round-trip"],
    })

    service = KnowledgeService()
    outcomes = await ingest_workspace(service, workspace.root)
    ids = {o.doc_id for o in outcomes}
    assert {"todo-app/README.md", "todo-app/ARCHITECTURE.md",
            "todo-app/artifacts/prd.json"} <= ids

    hits = await service.search("layered architecture", project="todo-app")
    assert any(c.doc_id == "todo-app/ARCHITECTURE.md" for c in hits)
    # Attribution points back into the workspace on disk.
    src = service.source_of("todo-app/ARCHITECTURE.md")
    assert src is not None and src.kind == "workspace"
    assert str(workspace.root) in src.locator


async def test_openapi_ingest() -> None:
    service = KnowledgeService()
    outcome = await ingest_openapi(service, {
        "info": {"title": "Todo API", "description": "The todo service API."},
        "paths": {
            "/items": {
                "get": {"summary": "List todo items",
                        "responses": {"200": {}}},
                "post": {"summary": "Create a todo item",
                         "responses": {"201": {}}},
            },
        },
        "components": {"schemas": {"Item": {}}},
    }, doc_id="todo-api", locator="openapi/todo.json")
    assert outcome.action == "indexed"
    hits = await service.search("create a todo item")
    assert hits and hits[0].doc_id == "todo-api"
    assert hits[0].source.kind == "openapi"


async def test_pdf_requires_a_real_extractor(tmp_path: Path) -> None:
    pdf = tmp_path / "spec.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    service = KnowledgeService()
    with pytest.raises(UnsupportedSourceError, match="no PDF text extractor"):
        await ingest_pdf(service, pdf)

    outcome = await ingest_pdf(
        service, pdf, extract_text=lambda p: "Extracted spec text about quotas."
    )
    assert outcome.action == "indexed"
    hits = await service.search("quotas")
    assert hits and hits[0].source.kind == "pdf"
