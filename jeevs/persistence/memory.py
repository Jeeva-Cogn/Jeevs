"""SQLite backend for the :class:`jeevs.memory.MemoryStore` protocol.

The durable replacement for :class:`jeevs.memory.InMemoryMemoryStore`,
promised since Phase 1 ("SQLite under ``.jeevs/memory``"). Semantics match
the reference store exactly — same supersession rules, same filters, same
relevance ranking — because the protocol's only quality promise is "best
first" and callers must not be able to tell backends apart:

- SQL narrows the candidate set (kind, subject, confidence, supersession)
  with parameterized statements only (SEC-5: no string-built SQL).
- Ranking (token overlap against subject + content) happens in Python with
  the identical scoring function, so ordering agrees with the reference
  implementation record-for-record.

All database work runs in worker threads; the event loop never blocks.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
from pathlib import Path

from jeevs.memory import MemoryQuery, MemoryRecord
from jeevs.persistence.serialization import decode_memory_record, encode_memory_record


def _tokens(text: str) -> set[str]:
    return {t for t in "".join(c.lower() if c.isalnum() else " " for c in text).split() if t}


class SqliteMemoryStore:
    """Durable memory store: one SQLite file, full protocol semantics."""

    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS memory_records ("
                " record_id TEXT PRIMARY KEY,"
                " kind TEXT NOT NULL,"
                " subject TEXT NOT NULL,"
                " confidence REAL NOT NULL,"
                " created_at TEXT NOT NULL,"
                " payload TEXT NOT NULL)"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS memory_superseded ("
                " record_id TEXT PRIMARY KEY)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memory_kind_subject"
                " ON memory_records (kind, subject)"
            )
            self._conn.commit()

    async def write(self, record: MemoryRecord) -> None:
        payload = json.dumps(encode_memory_record(record))

        def _write() -> None:
            with self._lock:
                if record.supersedes:
                    self._conn.execute(
                        "INSERT OR IGNORE INTO memory_superseded (record_id) VALUES (?)",
                        (record.supersedes,),
                    )
                self._conn.execute(
                    "INSERT INTO memory_records"
                    " (record_id, kind, subject, confidence, created_at, payload)"
                    " VALUES (?, ?, ?, ?, ?, ?)"
                    " ON CONFLICT (record_id) DO UPDATE SET"
                    " kind = excluded.kind, subject = excluded.subject,"
                    " confidence = excluded.confidence,"
                    " created_at = excluded.created_at, payload = excluded.payload",
                    (
                        record.record_id,
                        record.kind.value,
                        record.subject,
                        record.confidence,
                        record.created_at.isoformat(),
                        payload,
                    ),
                )
                self._conn.commit()

        await asyncio.to_thread(_write)

    async def recall(self, query: MemoryQuery) -> list[MemoryRecord]:
        kinds = [k.value for k in query.kinds]
        if not kinds:
            return []
        placeholders = ", ".join("?" for _ in kinds)
        sql = (
            "SELECT payload FROM memory_records"
            f" WHERE kind IN ({placeholders})"
            " AND confidence >= ?"
            " AND record_id NOT IN (SELECT record_id FROM memory_superseded)"
        )
        params: list[object] = [*kinds, query.min_confidence]
        if query.subject is not None:
            sql += " AND subject = ?"
            params.append(query.subject)

        def _fetch() -> list[str]:
            with self._lock:
                return [r[0] for r in self._conn.execute(sql, params).fetchall()]

        rows = await asyncio.to_thread(_fetch)
        query_tokens = _tokens(query.text)
        scored: list[tuple[float, MemoryRecord]] = []
        for raw in rows:
            record = decode_memory_record(json.loads(raw))
            if query.tags and not set(query.tags) & set(record.tags):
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
        def _forget() -> bool:
            with self._lock:
                self._conn.execute(
                    "DELETE FROM memory_superseded WHERE record_id = ?", (record_id,)
                )
                cursor = self._conn.execute(
                    "DELETE FROM memory_records WHERE record_id = ?", (record_id,)
                )
                self._conn.commit()
            return cursor.rowcount > 0

        return await asyncio.to_thread(_forget)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
