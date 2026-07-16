"""Knowledge system — curated engineering reference material.

Knowledge is distinct from memory: memory is what the OS *learned by working*
(automatic, per-installation); knowledge is what the OS *was given to study*
(curated, versioned, reviewed). Framework guides, internal conventions, API
references, architecture decision records — anything a human deliberately
places under a configured knowledge directory becomes retrievable context.

Pipeline: source files → :class:`Document` (parsed, with metadata) →
:class:`Chunk` (token-bounded retrieval units) → index. The index is a
:class:`ContextSource` for the context engine; like memory, knowledge is
never queried ad hoc by callers.

Domains are first-class so retrieval can be scoped to the stack in play:
a Flutter task should rank ``flutter``-domain chunks above ``fastapi`` ones
even when text similarity is comparable.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class KnowledgeDomain(StrEnum):
    """The engineering domains this installation is optimized for."""

    SOFTWARE_ENGINEERING = "software-engineering"  # cross-cutting practice
    WEB = "web"                                    # websites, frontend, SSR
    ANDROID = "android"                            # native Android (Kotlin)
    FLUTTER = "flutter"                            # Flutter/Dart apps
    PYTHON = "python"                              # Python language/stdlib
    FASTAPI = "fastapi"                            # FastAPI services, APIs
    AI_INTEGRATION = "ai-integration"              # LLM APIs, agents, RAG
    PRODUCTION = "production"                      # deploy, observability, SRE


@dataclass(frozen=True, slots=True)
class Document:
    """One knowledge source file after parsing.

    ``content_hash`` drives incremental re-indexing: an unchanged file is
    never re-chunked. ``authority`` lets curated internal conventions outrank
    imported third-party material at equal relevance.
    """

    doc_id: str                 # stable: relative path within a knowledge dir
    title: str
    domain: KnowledgeDomain
    content_hash: str
    authority: float = 0.5      # 0.0–1.0; internal standards ≈ 0.9
    tags: tuple[str, ...] = ()

    @staticmethod
    def hash_content(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Chunk:
    """A token-bounded retrieval unit belonging to one document."""

    chunk_id: str               # f"{doc_id}#{ordinal}"
    doc_id: str
    ordinal: int
    text: str
    token_count: int
    heading_path: tuple[str, ...] = ()  # e.g. ("Deployment", "Health checks")


@dataclass(frozen=True, slots=True)
class KnowledgeQuery:
    text: str
    domains: tuple[KnowledgeDomain, ...] = ()  # empty = all domains
    limit: int = 10


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    chunk: Chunk
    document: Document
    score: float                # combined relevance × authority


class KnowledgeIndex(Protocol):
    """Index contract. The Phase 1 reference implementation is keyword/BM25

    over SQLite FTS; embedding search is a drop-in replacement behind the
    same protocol."""

    async def index_document(self, document: Document, chunks: list[Chunk]) -> None: ...

    async def remove_document(self, doc_id: str) -> None: ...

    async def search(self, query: KnowledgeQuery) -> list[ScoredChunk]: ...

    async def stats(self) -> dict[str, int]:
        """Per-domain document and chunk counts, for the metrics system."""
        ...
