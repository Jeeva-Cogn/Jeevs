"""The key/value contract holds identically across all three backends."""

from pathlib import Path

import pytest

from jeevs.persistence import (
    FileKeyValueStore,
    InMemoryKeyValueStore,
    KeyValueStore,
    SqliteKeyValueStore,
)
from jeevs.persistence.kv import InvalidKeyError


def build(backend: str, tmp_path: Path) -> KeyValueStore:
    if backend == "memory":
        return InMemoryKeyValueStore()
    if backend == "file":
        return FileKeyValueStore(tmp_path / "kv")
    return SqliteKeyValueStore(tmp_path / "kv.db")


@pytest.fixture(params=["memory", "file", "sqlite"])
def store(request, tmp_path: Path) -> KeyValueStore:
    return build(request.param, tmp_path)


async def test_put_get_roundtrip(store: KeyValueStore) -> None:
    document = {"name": "invoice-api", "tags": ["fastapi", "postgres"], "n": 3}
    await store.put("projects", "invoice-api", document)
    assert await store.get("projects", "invoice-api") == document


async def test_get_absent_is_none(store: KeyValueStore) -> None:
    assert await store.get("projects", "ghost") is None


async def test_put_overwrites(store: KeyValueStore) -> None:
    await store.put("projects", "p", {"v": 1})
    await store.put("projects", "p", {"v": 2})
    assert await store.get("projects", "p") == {"v": 2}


async def test_delete(store: KeyValueStore) -> None:
    await store.put("sessions", "s-1", {"open": True})
    assert await store.delete("sessions", "s-1") is True
    assert await store.delete("sessions", "s-1") is False
    assert await store.get("sessions", "s-1") is None


async def test_namespaces_are_isolated(store: KeyValueStore) -> None:
    await store.put("projects", "same-key", {"kind": "project"})
    await store.put("sessions", "same-key", {"kind": "session"})
    assert (await store.get("projects", "same-key"))["kind"] == "project"
    assert await store.keys("projects") == ["same-key"]


async def test_keys_sorted(store: KeyValueStore) -> None:
    for key in ("bravo", "alpha", "charlie"):
        await store.put("ns", key, {})
    assert await store.keys("ns") == ["alpha", "bravo", "charlie"]
    assert await store.keys("empty-ns") == []


async def test_invalid_names_rejected(store: KeyValueStore) -> None:
    with pytest.raises(InvalidKeyError):
        await store.put("../escape", "k", {})
    with pytest.raises(InvalidKeyError):
        await store.put("ns", "k/../../etc", {})
    with pytest.raises(InvalidKeyError):
        await store.get("ns", "UPPER")


async def test_mutating_returned_document_does_not_leak(store: KeyValueStore) -> None:
    await store.put("ns", "k", {"items": [1]})
    first = await store.get("ns", "k")
    first["items"].append(2)
    assert await store.get("ns", "k") == {"items": [1]}


@pytest.mark.parametrize("backend", ["file", "sqlite"])
async def test_durability_across_reopen(backend: str, tmp_path: Path) -> None:
    store = build(backend, tmp_path)
    await store.put("config", "current", {"version": 7})
    if isinstance(store, SqliteKeyValueStore):
        store.close()
    reopened = build(backend, tmp_path)
    assert await reopened.get("config", "current") == {"version": 7}
