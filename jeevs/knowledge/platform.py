"""Jeevs Knowledge — the searchable organizational knowledge base.

This module gives the frozen knowledge contract (:mod:`jeevs.knowledge.system`)
its production implementation and the platform services around it:

- :class:`LexicalKnowledgeIndex` — a concrete :class:`KnowledgeIndex`:
  term-overlap retrieval with document-frequency weighting, combined with
  document authority. It is deliberately and honestly *lexical*: no
  embeddings are fabricated; an embedding index is a drop-in replacement
  behind the same frozen protocol.
- :class:`KnowledgeService` — indexing with **incremental** (content-hash
  skip) and **version-aware** (per-document version history) semantics,
  **source attribution** (every document carries a source locator),
  **project scoping** (isolation with a controlled shared scope), a
  **cross-reference graph** extracted from real links in the content, and
  **freshness tracking** (age per document, staleness report).
- :class:`Citation` / :class:`CitedAnswer` — every search hit and every
  answer passage cites its document, chunk, source locator, and version.
  ``answer()`` is extractive: it returns the actual passages that match,
  never a synthesized claim without a source.
- :class:`KnowledgeContextSource` — the bridge into the context engine
  (and therefore into ContextPack-assembled working sets): knowledge
  becomes candidate context items with provenance, exactly like memory.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from jeevs.context import ContextItem, ContextQuery, ContextTier
from jeevs.knowledge.system import (
    Chunk,
    Document,
    KnowledgeDomain,
    KnowledgeQuery,
    ScoredChunk,
)

_WORD = re.compile(r"[a-z0-9][a-z0-9_\-./]{1,}")
_MD_LINK = re.compile(r"\[[^\]]+\]\(([^)#\s]+)")


def tokenize(text: str) -> list[str]:
    # Trailing punctuation is not part of a term ("postgres." == "postgres");
    # interior dots/dashes survive so identifiers like "auth.py" stay whole.
    tokens = (t.rstrip("._-/") for t in _WORD.findall(text.lower()))
    return [t for t in tokens if len(t) >= 2]


def estimate_tokens(text: str) -> int:
    """Chars/4 heuristic — the same estimate ContextPack uses."""
    return max(1, len(text) // 4)


class UnsupportedSourceError(RuntimeError):
    """The source type needs a capability that was not provided (e.g. a PDF
    text extractor). The gap is named instead of silently skipped."""


@dataclass(frozen=True, slots=True)
class SourceRef:
    """Where a document came from — the attribution behind every citation."""

    kind: str                   # "markdown" | "repository" | "workspace" | ...
    locator: str                # path / URL / workspace id
    project: str = ""           # "" = shared organizational knowledge


@dataclass(frozen=True, slots=True)
class DocumentVersion:
    version: int
    content_hash: str
    indexed_at: str             # ISO timestamp


@dataclass(frozen=True, slots=True)
class Citation:
    """One cited passage: the text plus exactly where it lives."""

    doc_id: str
    title: str
    chunk_id: str
    text: str
    source: SourceRef
    version: int
    score: float
    heading_path: tuple[str, ...] = ()

    def reference(self) -> str:
        heading = " > ".join(self.heading_path)
        where = f"{self.source.kind}:{self.source.locator}"
        suffix = f" § {heading}" if heading else ""
        return f"[{self.doc_id} v{self.version}]({where}){suffix}"


@dataclass(frozen=True, slots=True)
class CitedAnswer:
    """An extractive answer: the question, the passages that address it,
    and their citations. No passage, no claim."""

    question: str
    passages: tuple[Citation, ...]

    @property
    def found(self) -> bool:
        return bool(self.passages)

    def render(self) -> str:
        if not self.passages:
            return (f"Q: {self.question}\n\nNo indexed knowledge addresses "
                    "this question. (Honest miss — nothing was invented.)")
        lines = [f"Q: {self.question}", ""]
        for i, passage in enumerate(self.passages, 1):
            lines.append(f"{i}. {passage.text.strip()}")
            lines.append(f"   — {passage.reference()}")
        return "\n".join(lines)


@dataclass(slots=True)
class _Entry:
    document: Document
    chunks: list[Chunk]
    term_freq: dict[str, dict[str, int]] = field(default_factory=dict)


class LexicalKnowledgeIndex:
    """Concrete :class:`KnowledgeIndex`: term overlap × idf × authority."""

    def __init__(self) -> None:
        self._entries: dict[str, _Entry] = {}
        self._doc_freq: dict[str, int] = {}

    async def index_document(self, document: Document, chunks: list[Chunk]) -> None:
        await self.remove_document(document.doc_id)
        entry = _Entry(document=document, chunks=list(chunks))
        seen_terms: set[str] = set()
        for chunk in chunks:
            freq: dict[str, int] = {}
            for term in tokenize(chunk.text):
                freq[term] = freq.get(term, 0) + 1
            entry.term_freq[chunk.chunk_id] = freq
            seen_terms.update(freq)
        for term in seen_terms:
            self._doc_freq[term] = self._doc_freq.get(term, 0) + 1
        self._entries[document.doc_id] = entry

    async def remove_document(self, doc_id: str) -> None:
        entry = self._entries.pop(doc_id, None)
        if entry is None:
            return
        seen: set[str] = set()
        for freq in entry.term_freq.values():
            seen.update(freq)
        for term in seen:
            remaining = self._doc_freq.get(term, 1) - 1
            if remaining <= 0:
                self._doc_freq.pop(term, None)
            else:
                self._doc_freq[term] = remaining

    async def search(self, query: KnowledgeQuery) -> list[ScoredChunk]:
        terms = tokenize(query.text)
        if not terms:
            return []
        total_docs = max(1, len(self._entries))
        scored: list[ScoredChunk] = []
        for entry in self._entries.values():
            if query.domains and entry.document.domain not in query.domains:
                continue
            for chunk in entry.chunks:
                freq = entry.term_freq.get(chunk.chunk_id, {})
                relevance = 0.0
                for term in terms:
                    if term in freq:
                        idf = 1.0 + math.log(
                            total_docs / (1 + self._doc_freq.get(term, 0))
                        )
                        relevance += (1 + math.log(freq[term])) * max(idf, 0.1)
                if relevance <= 0:
                    continue
                normalized = relevance / (1 + math.log(1 + chunk.token_count))
                score = normalized * (0.5 + entry.document.authority / 2)
                scored.append(ScoredChunk(chunk, entry.document, score))
        scored.sort(key=lambda s: s.score, reverse=True)
        return scored[: query.limit]

    async def stats(self) -> dict[str, int]:
        stats: dict[str, int] = {}
        for entry in self._entries.values():
            domain = entry.document.domain.value
            stats[f"documents:{domain}"] = stats.get(f"documents:{domain}", 0) + 1
            stats[f"chunks:{domain}"] = (
                stats.get(f"chunks:{domain}", 0) + len(entry.chunks)
            )
        stats["documents"] = len(self._entries)
        stats["chunks"] = sum(len(e.chunks) for e in self._entries.values())
        return stats


def chunk_text(doc_id: str, text: str, *, max_tokens: int = 400) -> list[Chunk]:
    """Heading-aware chunking: split on markdown headings, then keep each
    chunk under ``max_tokens`` by paragraph packing."""
    sections: list[tuple[tuple[str, ...], str]] = []
    heading_stack: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            sections.append((tuple(heading_stack), body))
        buffer.clear()

    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if match:
            flush()
            level = len(match.group(1))
            del heading_stack[level - 1:]
            heading_stack.append(match.group(2).strip())
        else:
            buffer.append(line)
    flush()
    if not sections:
        sections = [((), text.strip())]

    chunks: list[Chunk] = []
    ordinal = 0
    for heading_path, body in sections:
        paragraphs = [p for p in re.split(r"\n\s*\n", body) if p.strip()]
        current: list[str] = []
        current_tokens = 0
        for paragraph in paragraphs:
            p_tokens = estimate_tokens(paragraph)
            if current and current_tokens + p_tokens > max_tokens:
                chunks.append(Chunk(
                    chunk_id=f"{doc_id}#{ordinal}", doc_id=doc_id,
                    ordinal=ordinal, text="\n\n".join(current),
                    token_count=current_tokens, heading_path=heading_path,
                ))
                ordinal += 1
                current, current_tokens = [], 0
            current.append(paragraph)
            current_tokens += p_tokens
        if current:
            chunks.append(Chunk(
                chunk_id=f"{doc_id}#{ordinal}", doc_id=doc_id,
                ordinal=ordinal, text="\n\n".join(current),
                token_count=current_tokens, heading_path=heading_path,
            ))
            ordinal += 1
    return chunks


@dataclass(frozen=True, slots=True)
class IndexOutcome:
    """What one ingest actually did — indexed, updated, or skipped."""

    doc_id: str
    action: str                 # "indexed" | "updated" | "unchanged"
    version: int
    chunks: int


class KnowledgeService:
    """The organizational knowledge base over one index."""

    def __init__(self, index: LexicalKnowledgeIndex | None = None) -> None:
        self.index = index or LexicalKnowledgeIndex()
        self._sources: dict[str, SourceRef] = {}
        self._versions: dict[str, list[DocumentVersion]] = {}
        self._references: dict[str, tuple[str, ...]] = {}
        self._indexed_at: dict[str, datetime] = {}

    # -- ingestion (incremental + version-aware) ------------------------------

    async def ingest(
        self,
        doc_id: str,
        title: str,
        text: str,
        source: SourceRef,
        *,
        domain: KnowledgeDomain = KnowledgeDomain.SOFTWARE_ENGINEERING,
        authority: float = 0.5,
        tags: tuple[str, ...] = (),
    ) -> IndexOutcome:
        """Index one document; unchanged content is skipped, changed content
        becomes the next version (the version history is kept)."""
        content_hash = Document.hash_content(text)
        history = self._versions.get(doc_id, [])
        if history and history[-1].content_hash == content_hash:
            return IndexOutcome(doc_id, "unchanged", history[-1].version,
                                chunks=0)
        version = (history[-1].version + 1) if history else 1
        document = Document(
            doc_id=doc_id, title=title, domain=domain,
            content_hash=content_hash, authority=authority, tags=tags,
        )
        chunks = chunk_text(doc_id, text)
        await self.index.index_document(document, chunks)
        now = datetime.now(UTC)
        self._versions.setdefault(doc_id, []).append(
            DocumentVersion(version, content_hash, now.isoformat())
        )
        self._sources[doc_id] = source
        self._indexed_at[doc_id] = now
        self._references[doc_id] = self._extract_references(text)
        return IndexOutcome(
            doc_id, "indexed" if version == 1 else "updated", version,
            chunks=len(chunks),
        )

    async def remove(self, doc_id: str) -> None:
        await self.index.remove_document(doc_id)
        self._sources.pop(doc_id, None)
        self._indexed_at.pop(doc_id, None)
        self._references.pop(doc_id, None)
        # The version history is kept deliberately: removal is an event in
        # the document's life, not an erasure of its past.

    # -- retrieval with citations ---------------------------------------------

    async def search(
        self,
        text: str,
        *,
        domains: tuple[KnowledgeDomain, ...] = (),
        project: str = "",
        limit: int = 8,
    ) -> tuple[Citation, ...]:
        """Cited search. ``project`` scoping: hits from that project plus
        shared (project-less) knowledge; other projects stay invisible."""
        hits = await self.index.search(KnowledgeQuery(
            text=text, domains=domains, limit=limit * 3,
        ))
        citations: list[Citation] = []
        for hit in hits:
            source = self._sources.get(hit.document.doc_id)
            if source is None:
                continue
            if project and source.project and source.project != project:
                continue
            history = self._versions.get(hit.document.doc_id, [])
            citations.append(Citation(
                doc_id=hit.document.doc_id,
                title=hit.document.title,
                chunk_id=hit.chunk.chunk_id,
                text=hit.chunk.text,
                source=source,
                version=history[-1].version if history else 1,
                score=round(hit.score, 4),
                heading_path=hit.chunk.heading_path,
            ))
            if len(citations) >= limit:
                break
        return tuple(citations)

    async def answer(
        self, question: str, *, project: str = "", limit: int = 3
    ) -> CitedAnswer:
        """Extractive question answering: the top passages, cited. An empty
        result is an honest miss, never a fabricated answer."""
        return CitedAnswer(
            question=question,
            passages=await self.search(question, project=project, limit=limit),
        )

    # -- attribution, relationships, freshness --------------------------------

    def source_of(self, doc_id: str) -> SourceRef | None:
        return self._sources.get(doc_id)

    def history(self, doc_id: str) -> tuple[DocumentVersion, ...]:
        return tuple(self._versions.get(doc_id, ()))

    def cross_references(self) -> dict[str, tuple[str, ...]]:
        """doc_id → doc_ids it links to (only links that resolve to indexed
        documents — dangling links are not edges)."""
        known = set(self._sources)
        return {
            doc_id: tuple(ref for ref in refs if ref in known)
            for doc_id, refs in self._references.items()
        }

    def related(self, doc_id: str) -> tuple[str, ...]:
        """Documents referencing or referenced by ``doc_id``."""
        graph = self.cross_references()
        outgoing = set(graph.get(doc_id, ()))
        incoming = {d for d, refs in graph.items() if doc_id in refs}
        return tuple(sorted((outgoing | incoming) - {doc_id}))

    def freshness(self, *, stale_after: timedelta = timedelta(days=30)
                  ) -> dict[str, Any]:
        now = datetime.now(UTC)
        ages = {
            doc_id: (now - at) for doc_id, at in self._indexed_at.items()
        }
        stale = sorted(d for d, age in ages.items() if age > stale_after)
        return {
            "documents": len(ages),
            "stale": stale,
            "oldest": max(ages, key=lambda d: ages[d]) if ages else None,
            "newest": min(ages, key=lambda d: ages[d]) if ages else None,
        }

    async def stats(self) -> dict[str, int]:
        return await self.index.stats()

    @staticmethod
    def _extract_references(text: str) -> tuple[str, ...]:
        refs = []
        for target in _MD_LINK.findall(text):
            cleaned = target.strip().lstrip("./")
            if cleaned:
                refs.append(cleaned)
        return tuple(dict.fromkeys(refs))


class KnowledgeContextSource:
    """The bridge into the context engine: knowledge as candidate context.

    Registered on a :class:`jeevs.context.ContextAssembler` (e.g. through
    ``PrimeServices.extra_context_sources``), so directive steps — and any
    ContextPack-style working set built through the assembler — can carry
    cited organizational knowledge."""

    def __init__(self, service: KnowledgeService, *, project: str = "",
                 limit: int = 5, tier: ContextTier = ContextTier.STANDARD
                 ) -> None:
        self._service = service
        self._project = project
        self._limit = limit
        self._tier = tier

    @property
    def name(self) -> str:
        return "knowledge"

    async def collect(self, query: ContextQuery) -> list[ContextItem]:
        citations = await self._service.search(
            f"{query.purpose} {query.description}",
            project=self._project, limit=self._limit,
        )
        top = citations[0].score if citations else 1.0
        return [
            ContextItem(
                key=f"knowledge:{c.chunk_id}",
                content=f"{c.text}\n[source: {c.reference()}]",
                token_count=estimate_tokens(c.text) + 16,
                tier=self._tier,
                relevance=min(1.0, c.score / top) if top else 0.0,
                provenance=f"knowledge:{c.source.kind}:{c.source.locator}",
            )
            for c in citations
        ]
