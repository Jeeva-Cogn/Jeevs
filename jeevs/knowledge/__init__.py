"""Knowledge system — curated, versioned engineering reference material.

The frozen contract (:class:`KnowledgeDomain`, :class:`Document`,
:class:`Chunk`, :class:`KnowledgeQuery`, the :class:`KnowledgeIndex`
protocol) plus the knowledge platform built on it: a concrete lexical
index, versioned/cited/attributed ingestion, source ingestors (markdown,
repositories via ContextPack, workspaces, OpenAPI, PDFs via injected
extractors), and the context-engine bridge.
See ``docs/subsystems/knowledge-system.md`` for the full design.
"""

from jeevs.knowledge.platform import (
    Citation,
    CitedAnswer,
    DocumentVersion,
    IndexOutcome,
    KnowledgeContextSource,
    KnowledgeService,
    LexicalKnowledgeIndex,
    SourceRef,
    UnsupportedSourceError,
    chunk_text,
)
from jeevs.knowledge.sources import (
    ingest_markdown_tree,
    ingest_openapi,
    ingest_pdf,
    ingest_repository,
    ingest_workspace,
)
from jeevs.knowledge.system import (
    Chunk,
    Document,
    KnowledgeDomain,
    KnowledgeIndex,
    KnowledgeQuery,
    ScoredChunk,
)

__all__ = [
    "Chunk",
    "Citation",
    "CitedAnswer",
    "Document",
    "DocumentVersion",
    "IndexOutcome",
    "KnowledgeContextSource",
    "KnowledgeDomain",
    "KnowledgeIndex",
    "KnowledgeQuery",
    "KnowledgeService",
    "LexicalKnowledgeIndex",
    "ScoredChunk",
    "SourceRef",
    "UnsupportedSourceError",
    "chunk_text",
    "ingest_markdown_tree",
    "ingest_openapi",
    "ingest_pdf",
    "ingest_repository",
    "ingest_workspace",
]
