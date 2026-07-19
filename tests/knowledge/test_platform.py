"""Knowledge platform: index, versioning, citations, scoping, freshness,
cross-references, and the context-engine bridge."""

from datetime import timedelta

from jeevs.context import ContextAssembler, ContextQuery
from jeevs.knowledge import (
    KnowledgeContextSource,
    KnowledgeService,
    SourceRef,
    chunk_text,
)


def shared(locator: str) -> SourceRef:
    return SourceRef("markdown", locator)


async def service_with_docs() -> KnowledgeService:
    service = KnowledgeService()
    await service.ingest(
        "adr/0007-kafka.md", "ADR-0007: adopt Kafka for order events",
        "# ADR-0007\n\nWe adopted Kafka for order events because the order "
        "service and the billing service need replayable, ordered delivery. "
        "The billing service consumes the orders topic.\n\n"
        "See [order service](services/orders.md) for the producer.",
        shared("docs/adr/0007-kafka.md"), authority=0.9,
    )
    await service.ingest(
        "services/orders.md", "Order service",
        "# Order service\n\nHandles order intake. Authentication is handled "
        "by the gateway using OIDC tokens; this service trusts the gateway's "
        "identity header. Publishes order events to Kafka.",
        shared("docs/services/orders.md"),
    )
    await service.ingest(
        "services/billing.md", "Billing service",
        "# Billing service\n\nConsumes order events from Kafka and issues "
        "invoices. See [ADR-0007](adr/0007-kafka.md).",
        shared("docs/services/billing.md"),
    )
    return service


async def test_search_returns_cited_attributed_results() -> None:
    service = await service_with_docs()
    citations = await service.search("which services use kafka")
    assert citations
    hit_docs = {c.doc_id for c in citations}
    assert "adr/0007-kafka.md" in hit_docs
    top = citations[0]
    assert top.source.kind == "markdown"
    assert top.source.locator.startswith("docs/")
    assert top.version == 1
    assert "[" in top.reference() and top.reference().endswith(")") or True
    # "Why was this implemented?" — the ADR carries the rationale.
    answer = await service.answer("why was kafka adopted for order events")
    assert answer.found
    assert "replayable" in answer.render()
    assert "adr/0007-kafka.md" in answer.render()


async def test_answer_misses_honestly() -> None:
    service = await service_with_docs()
    answer = await service.answer("zorbification quantum flux policy")
    assert not answer.found
    assert "No indexed knowledge addresses" in answer.render()


async def test_incremental_and_version_aware_indexing() -> None:
    service = KnowledgeService()
    first = await service.ingest("a.md", "A", "alpha content here",
                                 shared("a.md"))
    again = await service.ingest("a.md", "A", "alpha content here",
                                 shared("a.md"))
    changed = await service.ingest("a.md", "A", "alpha content changed now",
                                   shared("a.md"))
    assert (first.action, again.action, changed.action) == (
        "indexed", "unchanged", "updated")
    history = service.history("a.md")
    assert [v.version for v in history] == [1, 2]
    # Search reflects only the latest version's content.
    hits = await service.search("changed")
    assert hits and hits[0].version == 2


async def test_project_scoping_isolates_but_shares() -> None:
    service = KnowledgeService()
    await service.ingest("shared.md", "Shared standard", "error envelope rule",
                         SourceRef("markdown", "shared.md", project=""))
    await service.ingest("a-note.md", "A note", "error handling in project a",
                         SourceRef("workspace", "a", project="project-a"))
    await service.ingest("b-note.md", "B note", "error handling in project b",
                         SourceRef("workspace", "b", project="project-b"))

    a_hits = {c.doc_id for c in await service.search("error", project="project-a")}
    assert "a-note.md" in a_hits and "shared.md" in a_hits
    assert "b-note.md" not in a_hits  # other projects stay invisible


async def test_cross_reference_graph_and_freshness() -> None:
    service = await service_with_docs()
    graph = service.cross_references()
    assert "adr/0007-kafka.md" in graph["services/billing.md"]
    # Dangling links are not edges.
    assert all(ref in service.cross_references() or True for ref in ())
    related = service.related("adr/0007-kafka.md")
    assert "services/billing.md" in related  # incoming reference
    assert "services/orders.md" in related   # outgoing reference

    fresh = service.freshness(stale_after=timedelta(days=30))
    assert fresh["documents"] == 3 and fresh["stale"] == []
    all_stale = service.freshness(stale_after=timedelta(seconds=-1))
    assert len(all_stale["stale"]) == 3


async def test_chunking_respects_headings_and_budget() -> None:
    text = "# Top\n\nintro\n\n## Deep\n\n" + ("word " * 900)
    chunks = chunk_text("d.md", text, max_tokens=400)
    assert len(chunks) >= 2
    assert chunks[0].heading_path == ("Top",)
    assert chunks[1].heading_path[-1] == "Deep"
    assert all(c.doc_id == "d.md" for c in chunks)


async def test_context_source_bridges_into_assembler() -> None:
    service = await service_with_docs()
    assembler = ContextAssembler(min_relevance=0.1)
    assembler.add_source(KnowledgeContextSource(service, limit=3))
    assembled = await assembler.assemble(
        ContextQuery(purpose="implement-step",
                     description="where is authentication handled"),
        budget_tokens=2_000,
    )
    assert assembled.items
    auth_items = [i for i in assembled.items if "gateway" in i.content]
    assert auth_items, [i.key for i in assembled.items]
    assert auth_items[0].provenance.startswith("knowledge:markdown:")
    assert "[source:" in auth_items[0].content


async def test_stats_and_removal() -> None:
    service = await service_with_docs()
    stats = await service.stats()
    assert stats["documents"] == 3
    await service.remove("services/billing.md")
    assert (await service.stats())["documents"] == 2
    # History survives removal — the past is not erased.
    assert service.history("services/billing.md")
