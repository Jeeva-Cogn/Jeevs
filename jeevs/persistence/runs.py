"""SQLite backend for the :class:`jeevs.workflow.RunStore` protocol.

The durable replacement for :class:`jeevs.workflow.InMemoryRunStore`. The
workflow engine's save-before-act discipline means every state transition
passes through :meth:`save`, so this store is also the crash-recovery
journal: after a restart, :meth:`load` reconstructs any saved run from its
snapshot and orchestration can resume from the last saved transition.

Design: write-through with a live-object cache. Within one process, the
engine holds mutable :class:`WorkflowRun` objects and expects ``load`` to
return the authoritative instance — the cache preserves that identity
(matching the reference store) while every ``save`` also writes a durable
JSON snapshot. After a restart the cache is empty and ``load`` decodes the
snapshot; the fidelity contract is stated in
:mod:`jeevs.persistence.serialization`.

The cache is named ``_runs`` — the same private attribute the reference
:class:`jeevs.workflow.InMemoryRunStore` exposes — so the intelligence
collector's directive ingestion (which reads ``runs._runs`` on whichever
store Prime is composed with) works identically against this backend.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
from pathlib import Path

from jeevs.persistence.serialization import decode_run, encode_run
from jeevs.workflow import RunStatus, UnknownRunError, WorkflowRun

_TERMINAL = frozenset({RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED})


class SqliteRunStore:
    """Durable run store: snapshots in SQLite, live objects in-process."""

    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._runs: dict[str, WorkflowRun] = {}
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS workflow_runs ("
                " run_id TEXT PRIMARY KEY,"
                " status TEXT NOT NULL,"
                " snapshot TEXT NOT NULL)"
            )
            self._conn.commit()

    async def save(self, run: WorkflowRun) -> None:
        # Encoding happens before anything is written: a run that cannot be
        # snapshotted (unserializable step output) must fail loudly here.
        snapshot = json.dumps(encode_run(run))
        self._runs[run.run_id] = run

        def _save() -> None:
            with self._lock:
                self._conn.execute(
                    "INSERT INTO workflow_runs (run_id, status, snapshot)"
                    " VALUES (?, ?, ?)"
                    " ON CONFLICT (run_id) DO UPDATE SET"
                    " status = excluded.status, snapshot = excluded.snapshot",
                    (run.run_id, run.status.value, snapshot),
                )
                self._conn.commit()

        await asyncio.to_thread(_save)

    async def load(self, run_id: str) -> WorkflowRun:
        live = self._runs.get(run_id)
        if live is not None:
            return live

        def _fetch() -> str | None:
            with self._lock:
                row = self._conn.execute(
                    "SELECT snapshot FROM workflow_runs WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
            return None if row is None else row[0]

        raw = await asyncio.to_thread(_fetch)
        if raw is None:
            raise UnknownRunError(run_id)
        run = decode_run(json.loads(raw))
        self._runs[run_id] = run
        return run

    async def list_active(self) -> list[str]:
        terminal = [s.value for s in _TERMINAL]
        placeholders = ", ".join("?" for _ in terminal)

        def _list() -> list[str]:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT run_id FROM workflow_runs"
                    f" WHERE status NOT IN ({placeholders}) ORDER BY run_id",
                    terminal,
                ).fetchall()
            return [r[0] for r in rows]

        return await asyncio.to_thread(_list)

    def evict(self, run_id: str) -> None:
        """Drop the live object (a terminal run no longer needs identity);

        the durable snapshot remains loadable."""
        self._runs.pop(run_id, None)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
