"""Knowledge system — curated, versioned engineering reference material.

Public contract: :class:`KnowledgeDomain`, :class:`Document`,
:class:`Chunk`, :class:`KnowledgeQuery`, the :class:`KnowledgeIndex` protocol.
See ``docs/subsystems/knowledge-system.md`` for the full design.
"""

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
    "Document",
    "KnowledgeDomain",
    "KnowledgeIndex",
    "KnowledgeQuery",
    "ScoredChunk",
]
