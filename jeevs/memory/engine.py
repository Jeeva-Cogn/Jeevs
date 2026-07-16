"""Memory engine — what the OS remembers between sessions.

Memory is split into three kinds, mirroring how engineering organizations
actually retain knowledge:

- **Episodic** — what happened: completed tasks, decisions taken, failures
  and their causes. Written automatically by the workflow engine; subject to
  time-based retention.
- **Semantic** — what is true: distilled facts about the user's projects,
  preferences, conventions, and environments. Written by consolidation (a
  periodic review of recent episodic records), not directly during work.
- **Procedural** — how to do things: proven procedures with success/failure
  statistics. Feeds the skill system; a procedure that keeps succeeding is a
  candidate to be promoted into a versioned skill.

Every write passes the ``PRE_MEMORY_WRITE`` hook point (redaction and
retention policies attach there). Reads happen through the context engine —
memory is a :class:`ContextSource`, not something callers query ad hoc — so
recall is always relevance-ranked and budget-bounded.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol


class MemoryKind(StrEnum):
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    """One remembered item.

    ``subject`` is a stable topic key (project name, technology, workflow id)
    used for scoped recall; ``confidence`` reflects how well-established the
    memory is and is raised by confirmations and lowered by contradictions
    during consolidation. Records are immutable — corrections are written as
    new records that ``supersedes`` the old one, preserving the audit trail.
    """

    kind: MemoryKind
    subject: str
    content: str
    source: str                       # who wrote it: subsystem or workflow id
    confidence: float = 0.7           # 0.0–1.0
    tags: tuple[str, ...] = ()
    supersedes: str | None = None     # record_id this replaces
    record_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class MemoryQuery:
    """A scoped recall request issued by the context engine."""

    kinds: tuple[MemoryKind, ...]
    subject: str | None = None        # exact subject scope, if known
    text: str = ""                    # free-text relevance query
    tags: tuple[str, ...] = ()
    limit: int = 20
    min_confidence: float = 0.0


class MemoryStore(Protocol):
    """Persistence contract. Phase 1 reference backend is SQLite under

    ``.jeevs/memory``; a vector-search backend can replace it later without
    changing callers, because ranking quality is the store's concern."""

    async def write(self, record: MemoryRecord) -> None: ...

    async def recall(self, query: MemoryQuery) -> list[MemoryRecord]:
        """Return matching records, best-first, already excluding records

        superseded by newer ones."""
        ...

    async def forget(self, record_id: str) -> bool:
        """Hard-delete a record (user-requested removal, redaction).

        Returns True if the record existed. Retention expiry also lands here.
        """
        ...


@dataclass(frozen=True, slots=True)
class ConsolidationReport:
    """Output of one consolidation pass over recent episodic memory."""

    reviewed: int
    promoted_semantic: int       # episodic patterns distilled into facts
    promoted_procedural: int     # repeated successes distilled into procedures
    contradictions_resolved: int
    expired: int                 # records removed by retention policy
