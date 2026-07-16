"""In-process reference implementation of the :class:`MemoryStore` protocol.

Process-lifetime storage with naive keyword ranking — the honest floor that
makes the memory contract executable today. The Phase 3 SQLite/FTS backend
replaces it behind the same protocol; callers cannot tell the difference
because the contract only promises "best first".
"""

from __future__ import annotations

from jeevs.memory.engine import MemoryQuery, MemoryRecord


def _tokens(text: str) -> set[str]:
    return {t for t in "".join(c.lower() if c.isalnum() else " " for c in text).split() if t}


class InMemoryMemoryStore:
    """Dict-backed store honoring supersession, filtering, and hard delete."""

    def __init__(self) -> None:
        self._records: dict[str, MemoryRecord] = {}
        self._superseded: set[str] = set()

    async def write(self, record: MemoryRecord) -> None:
        if record.supersedes:
            self._superseded.add(record.supersedes)
        self._records[record.record_id] = record

    async def recall(self, query: MemoryQuery) -> list[MemoryRecord]:
        query_tokens = _tokens(query.text)
        scored: list[tuple[float, MemoryRecord]] = []
        for record in self._records.values():
            if record.record_id in self._superseded:
                continue
            if record.kind not in query.kinds:
                continue
            if query.subject is not None and record.subject != query.subject:
                continue
            if query.tags and not set(query.tags) & set(record.tags):
                continue
            if record.confidence < query.min_confidence:
                continue
            if query_tokens:
                overlap = query_tokens & _tokens(f"{record.subject} {record.content}")
                if not overlap:
                    continue
                score = len(overlap) / len(query_tokens)
            else:
                score = 1.0
            scored.append((score, record))
        scored.sort(key=lambda pair: (pair[0], pair[1].created_at), reverse=True)
        return [record for _, record in scored[: query.limit]]

    async def forget(self, record_id: str) -> bool:
        self._superseded.discard(record_id)
        return self._records.pop(record_id, None) is not None
