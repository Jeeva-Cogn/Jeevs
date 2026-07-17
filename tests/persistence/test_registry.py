"""Backend registry: named selection, extension seam, honest defaults."""

from pathlib import Path

import pytest

from jeevs.memory import MemoryKind, MemoryQuery, MemoryRecord
from jeevs.persistence import (
    BackendUnavailableError,
    InMemoryKeyValueStore,
    PersistenceBackend,
    default_registry,
)


def test_default_backends() -> None:
    registry = default_registry()
    assert registry.names() == ("file", "memory", "sqlite")
    assert registry.get("memory").durable is False
    assert registry.get("sqlite").durable is True


def test_unknown_backend_is_a_clear_error() -> None:
    with pytest.raises(BackendUnavailableError, match="registered: file, memory, sqlite"):
        default_registry().get("postgresql")


def test_duplicate_registration_rejected() -> None:
    registry = default_registry()
    with pytest.raises(ValueError, match="already registered"):
        registry.register(PersistenceBackend(
            name="sqlite", durable=True,
            kv=lambda _: InMemoryKeyValueStore(),
            memory=lambda _: None,          # never reached
            runs=lambda _: None,
        ))


def test_custom_backend_registers_through_the_seam() -> None:
    registry = default_registry()
    registry.register(PersistenceBackend(
        name="custom-redis", durable=True,
        kv=lambda _: InMemoryKeyValueStore(),
        memory=lambda _: InMemoryKeyValueStore(),
        runs=lambda _: InMemoryKeyValueStore(),
    ))
    assert "custom-redis" in registry.names()


async def test_every_backend_builds_working_stores(tmp_path: Path) -> None:
    """The honesty rule, executable: each registered backend's factories

    build stores that satisfy their protocols end to end."""
    registry = default_registry()
    for name in registry.names():
        state_dir = tmp_path / name
        backend = registry.get(name)

        kv = backend.kv(state_dir)
        await kv.put("ns", "k", {"backend": name})
        assert (await kv.get("ns", "k")) == {"backend": name}

        memory = backend.memory(state_dir)
        rec = MemoryRecord(kind=MemoryKind.SEMANTIC, subject="s",
                           content="fact", source="test")
        await memory.write(rec)
        found = await memory.recall(MemoryQuery(kinds=(MemoryKind.SEMANTIC,)))
        assert [r.record_id for r in found] == [rec.record_id]

        runs = backend.runs(state_dir)
        assert await runs.list_active() == []
