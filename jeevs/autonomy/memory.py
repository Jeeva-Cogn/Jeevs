"""Tiered memory manager — organised recall over the frozen memory store.

The OS already provides durable, versioned, relevance-ranked memory
(:class:`jeevs.memory.MemoryStore`, with :class:`SqliteMemoryStore` as the
production backend): three kinds (episodic/semantic/procedural), immutable
records with supersession-based versioning, tag/subject filtering, and hard
delete for expiry. This module does **not** replace it. It organises it
into the cognitive tiers an autonomous system reasons in, and adds the two
operations the raw store leaves to callers — summarisation and expiry —
built entirely on the existing protocol.

Tiers, mapped onto the existing memory kinds (no new storage):

- **Short-term** — conversation turns and task notes. Episodic records
  tagged ``short-term``; time-bounded, expired by :meth:`expire`.
- **Working** — the active execution state of a run. This is the workflow
  run itself, held in the frozen :class:`jeevs.workflow.RunStore`; the
  manager exposes it here so "working memory" has one address, but it does
  not copy run state into the memory store (that would duplicate the
  authoritative record).
- **Long-term** — project facts, distilled knowledge, and learned
  preferences. Semantic records, scoped by subject; corrections supersede
  rather than mutate, so history is preserved.

Retrieval, indexing, versioning, and expiration are the store's; the
manager gives them tier-shaped names and a summarisation pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from jeevs.memory import MemoryKind, MemoryQuery, MemoryRecord, MemoryStore
from jeevs.workflow import RunStore, UnknownRunError, WorkflowRun

# Tags that mark a record's tier within the existing kinds.
SHORT_TERM_TAG = "short-term"
CONVERSATION_TAG = "conversation"
TASK_TAG = "task"
PROJECT_TAG = "project"
KNOWLEDGE_TAG = "knowledge"
PREFERENCE_TAG = "preference"


@dataclass(frozen=True, slots=True)
class MemorySummary:
    """A distilled view of a scope of memory (subject or tier)."""

    subject: str
    record_count: int
    kinds: tuple[str, ...]
    latest: str | None                 # ISO timestamp of the newest record
    digest: str                        # human-readable one-paragraph summary


class MemoryManager:
    """Tiered organisation over the frozen memory and run stores."""

    def __init__(self, store: MemoryStore, runs: RunStore | None = None) -> None:
        self._store = store
        self._runs = runs

    # -- short-term: conversation & task ---------------------------------------

    async def remember_turn(self, session: str, role: str, content: str, *,
                            source: str = "conversation") -> MemoryRecord:
        """Record one conversation turn (short-term, episodic)."""
        record = MemoryRecord(
            kind=MemoryKind.EPISODIC, subject=session,
            content=f"{role}: {content}", source=source,
            tags=(SHORT_TERM_TAG, CONVERSATION_TAG, role),
        )
        await self._store.write(record)
        return record

    async def remember_task(self, run_id: str, note: str, *,
                            source: str = "executor") -> MemoryRecord:
        """Record a task-level note (short-term, episodic)."""
        record = MemoryRecord(
            kind=MemoryKind.EPISODIC, subject=run_id, content=note,
            source=source, tags=(SHORT_TERM_TAG, TASK_TAG),
        )
        await self._store.write(record)
        return record

    async def conversation(self, session: str, *, limit: int = 50
                          ) -> list[MemoryRecord]:
        return await self._store.recall(MemoryQuery(
            kinds=(MemoryKind.EPISODIC,), subject=session,
            tags=(CONVERSATION_TAG,), limit=limit,
        ))

    async def task_memory(self, run_id: str, *, limit: int = 50
                         ) -> list[MemoryRecord]:
        return await self._store.recall(MemoryQuery(
            kinds=(MemoryKind.EPISODIC,), subject=run_id,
            tags=(TASK_TAG,), limit=limit,
        ))

    # -- working: active execution state ---------------------------------------

    async def working_state(self, run_id: str) -> WorkflowRun:
        """The active execution state — the authoritative run object.

        Working memory is the run itself; the manager reads it from the run
        store rather than copying it into the memory store."""
        if self._runs is None:
            raise MemoryUnavailable(
                "no run store bound; working memory requires a RunStore")
        try:
            return await self._runs.load(run_id)
        except UnknownRunError as exc:
            raise MemoryUnavailable(f"no active run {run_id!r}") from exc

    async def active_runs(self) -> list[str]:
        if self._runs is None:
            return []
        return await self._runs.list_active()

    # -- long-term: project, knowledge, preference -----------------------------

    async def remember_fact(self, project: str, fact: str, *,
                            confidence: float = 0.8,
                            source: str = "consolidation",
                            supersedes: str | None = None) -> MemoryRecord:
        record = MemoryRecord(
            kind=MemoryKind.SEMANTIC, subject=project, content=fact,
            source=source, confidence=confidence,
            tags=(PROJECT_TAG, KNOWLEDGE_TAG), supersedes=supersedes,
        )
        await self._store.write(record)
        return record

    async def remember_preference(self, scope: str, preference: str, *,
                                  confidence: float = 0.9,
                                  source: str = "operator",
                                  supersedes: str | None = None) -> MemoryRecord:
        """A learned preference (long-term, semantic). A new value

        supersedes the old, preserving the audit trail."""
        record = MemoryRecord(
            kind=MemoryKind.SEMANTIC, subject=scope, content=preference,
            source=source, confidence=confidence,
            tags=(PREFERENCE_TAG,), supersedes=supersedes,
        )
        await self._store.write(record)
        return record

    async def project_memory(self, project: str, *, text: str = "",
                             limit: int = 50) -> list[MemoryRecord]:
        return await self._store.recall(MemoryQuery(
            kinds=(MemoryKind.SEMANTIC,), subject=project, text=text,
            tags=(PROJECT_TAG,), limit=limit,
        ))

    async def preferences(self, scope: str, *, limit: int = 50
                         ) -> list[MemoryRecord]:
        return await self._store.recall(MemoryQuery(
            kinds=(MemoryKind.SEMANTIC,), subject=scope,
            tags=(PREFERENCE_TAG,), limit=limit,
        ))

    # -- retrieval (indexing/ranking is the store's) ---------------------------

    async def recall(self, text: str, *,
                     kinds: tuple[MemoryKind, ...] = (
                         MemoryKind.EPISODIC, MemoryKind.SEMANTIC),
                     subject: str | None = None,
                     tags: tuple[str, ...] = (),
                     limit: int = 20,
                     min_confidence: float = 0.0) -> list[MemoryRecord]:
        """Relevance-ranked recall across tiers — the store's ranking,

        exposed with a tier-agnostic signature."""
        return await self._store.recall(MemoryQuery(
            kinds=kinds, subject=subject, text=text, tags=tags,
            limit=limit, min_confidence=min_confidence,
        ))

    # -- summarisation ----------------------------------------------------------

    async def summarize(self, subject: str, *,
                        kinds: tuple[MemoryKind, ...] = (
                            MemoryKind.EPISODIC, MemoryKind.SEMANTIC),
                        limit: int = 200) -> MemorySummary:
        """A deterministic summary of a subject's memory.

        Extractive and honest: it reports counts, kinds, recency, and the
        highest-confidence recent contents — it does not invent a narrative
        or call a model (a model-backed summariser can layer on top through
        the cognition seam; this floor never fabricates)."""
        records = await self._store.recall(MemoryQuery(
            kinds=kinds, subject=subject, limit=limit,
        ))
        if not records:
            return MemorySummary(subject=subject, record_count=0, kinds=(),
                                 latest=None, digest="no memory for this subject")
        ordered = sorted(records, key=lambda r: r.created_at, reverse=True)
        kinds_present = tuple(sorted({r.kind.value for r in records}))
        top = sorted(records, key=lambda r: (r.confidence, r.created_at),
                     reverse=True)[:5]
        lines = "; ".join(r.content[:140] for r in top)
        digest = (f"{len(records)} record(s) about {subject!r} "
                  f"[{', '.join(kinds_present)}]: {lines}")
        return MemorySummary(
            subject=subject, record_count=len(records), kinds=kinds_present,
            latest=ordered[0].created_at.isoformat(), digest=digest,
        )

    # -- expiration (hard delete is the store's) -------------------------------

    async def expire(self, subject: str, *, older_than: timedelta,
                     kinds: tuple[MemoryKind, ...] = (MemoryKind.EPISODIC,),
                     now: datetime | None = None) -> int:
        """Delete short-term records older than a threshold.

        Retention lives here because the store's ``forget`` is the
        mechanism; policy is the caller's. Returns the number removed."""
        cutoff = (now or datetime.now(UTC)) - older_than
        records = await self._store.recall(MemoryQuery(
            kinds=kinds, subject=subject, limit=10_000,
        ))
        removed = 0
        for record in records:
            if record.created_at < cutoff and \
                    await self._store.forget(record.record_id):
                removed += 1
        return removed


class MemoryUnavailable(RuntimeError):
    """A requested memory tier is not available (e.g. no run store bound)."""
