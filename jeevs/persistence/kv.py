"""Namespaced key/value persistence — the control plane's storage primitive.

One contract, three backends:

- :class:`InMemoryKeyValueStore` — process lifetime; tests and ephemeral use.
- :class:`FileKeyValueStore` — one JSON document per key under a root
  directory; human-inspectable, no dependencies, fine for single-process use.
- :class:`SqliteKeyValueStore` — a single database file with transactional
  writes; the default durable backend (SEC-safe: parameterized statements
  only, WAL for concurrent readers).

Values are JSON documents (``dict``); the store owns encoding. Keys are
scoped by *namespace* ("sessions", "projects", "secrets", …) so one backend
serves every control-plane service without key collisions. All backends are
async; SQLite and file I/O run in worker threads so the event loop never
blocks on disk.
"""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Protocol

_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


class InvalidKeyError(ValueError):
    """Namespace or key fails the naming rule (lowercase, dots, dashes)."""


def _check(namespace: str, key: str | None = None) -> None:
    if not _NAME.match(namespace):
        raise InvalidKeyError(f"invalid namespace {namespace!r}")
    if key is not None and not _NAME.match(key):
        raise InvalidKeyError(f"invalid key {key!r}")


class KeyValueStore(Protocol):
    """Durable, namespaced JSON-document storage."""

    async def put(self, namespace: str, key: str, value: dict[str, Any]) -> None: ...

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        """The stored document, or None if absent."""
        ...

    async def delete(self, namespace: str, key: str) -> bool:
        """Remove the document; True if it existed."""
        ...

    async def keys(self, namespace: str) -> list[str]:
        """All keys in the namespace, sorted."""
        ...


class InMemoryKeyValueStore:
    """Dict-backed store; documents are deep-copied via JSON round-trip so

    callers cannot mutate stored state in place (same isolation the durable
    backends provide by construction)."""

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], str] = {}

    async def put(self, namespace: str, key: str, value: dict[str, Any]) -> None:
        _check(namespace, key)
        self._data[(namespace, key)] = json.dumps(value)

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        _check(namespace, key)
        raw = self._data.get((namespace, key))
        return None if raw is None else json.loads(raw)

    async def delete(self, namespace: str, key: str) -> bool:
        _check(namespace, key)
        return self._data.pop((namespace, key), None) is not None

    async def keys(self, namespace: str) -> list[str]:
        _check(namespace)
        return sorted(k for ns, k in self._data if ns == namespace)


class FileKeyValueStore:
    """One ``<root>/<namespace>/<key>.json`` document per entry.

    Writes are atomic (temp file + rename) so a crash mid-write never leaves
    a torn document behind.
    """

    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    def _path(self, namespace: str, key: str) -> Path:
        _check(namespace, key)
        return self._root / namespace / f"{key}.json"

    async def put(self, namespace: str, key: str, value: dict[str, Any]) -> None:
        path = self._path(namespace, key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
            tmp.replace(path)

        await asyncio.to_thread(_write)

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        path = self._path(namespace, key)

        def _read() -> dict[str, Any] | None:
            if not path.is_file():
                return None
            return json.loads(path.read_text(encoding="utf-8"))

        return await asyncio.to_thread(_read)

    async def delete(self, namespace: str, key: str) -> bool:
        path = self._path(namespace, key)

        def _delete() -> bool:
            if not path.is_file():
                return False
            path.unlink()
            return True

        return await asyncio.to_thread(_delete)

    async def keys(self, namespace: str) -> list[str]:
        _check(namespace)
        directory = self._root / namespace

        def _list() -> list[str]:
            if not directory.is_dir():
                return []
            return sorted(p.stem for p in directory.glob("*.json"))

        return await asyncio.to_thread(_list)


class SqliteKeyValueStore:
    """Single-file SQLite backend; the durable default.

    One connection guarded by a lock, used only from worker threads
    (``check_same_thread=False`` is safe because the lock serializes access).
    WAL mode keeps concurrent readers cheap.
    """

    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS kv ("
                " namespace TEXT NOT NULL,"
                " key TEXT NOT NULL,"
                " value TEXT NOT NULL,"
                " PRIMARY KEY (namespace, key))"
            )
            self._conn.commit()

    async def put(self, namespace: str, key: str, value: dict[str, Any]) -> None:
        _check(namespace, key)
        raw = json.dumps(value)

        def _put() -> None:
            with self._lock:
                self._conn.execute(
                    "INSERT INTO kv (namespace, key, value) VALUES (?, ?, ?)"
                    " ON CONFLICT (namespace, key) DO UPDATE SET value = excluded.value",
                    (namespace, key, raw),
                )
                self._conn.commit()

        await asyncio.to_thread(_put)

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        _check(namespace, key)

        def _get() -> dict[str, Any] | None:
            with self._lock:
                row = self._conn.execute(
                    "SELECT value FROM kv WHERE namespace = ? AND key = ?",
                    (namespace, key),
                ).fetchone()
            return None if row is None else json.loads(row[0])

        return await asyncio.to_thread(_get)

    async def delete(self, namespace: str, key: str) -> bool:
        _check(namespace, key)

        def _delete() -> bool:
            with self._lock:
                cursor = self._conn.execute(
                    "DELETE FROM kv WHERE namespace = ? AND key = ?",
                    (namespace, key),
                )
                self._conn.commit()
            return cursor.rowcount > 0

        return await asyncio.to_thread(_delete)

    async def keys(self, namespace: str) -> list[str]:
        _check(namespace)

        def _keys() -> list[str]:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT key FROM kv WHERE namespace = ? ORDER BY key",
                    (namespace,),
                ).fetchall()
            return [r[0] for r in rows]

        return await asyncio.to_thread(_keys)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
