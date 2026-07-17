"""Pluggable persistence backends — selection by name, extension by factory.

The control plane never constructs a concrete store; it asks the registry
for a backend by name ("sqlite", "file", "memory") and receives the three
stores every deployment needs: the key/value store, the memory store, and
the run store. A deployment that wants PostgreSQL, Redis, or object storage
registers a :class:`PersistenceBackend` with factories that build stores
satisfying the same protocols — the registry is the seam, exactly as the
plugin runtime is the seam for capability providers.

Honesty rule (same as the provider interfaces): a backend is registered
only when its factory builds a *working* store. This module therefore ships
three backends, not thirteen names — PostgreSQL/Redis/object-storage
entries belong to the deployments that can verify them, via
:meth:`PersistenceRegistry.register`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from jeevs.memory import InMemoryMemoryStore, MemoryStore
from jeevs.persistence.kv import (
    FileKeyValueStore,
    InMemoryKeyValueStore,
    KeyValueStore,
    SqliteKeyValueStore,
)
from jeevs.persistence.memory import SqliteMemoryStore
from jeevs.persistence.runs import SqliteRunStore
from jeevs.workflow import InMemoryRunStore, RunStore


class BackendUnavailableError(LookupError):
    """No backend registered under the requested name."""


@dataclass(frozen=True, slots=True)
class PersistenceBackend:
    """One named backend: three factories, each taking the state directory.

    ``durable`` states whether data survives process restart — the property
    deployments actually select on.
    """

    name: str
    durable: bool
    kv: Callable[[Path], KeyValueStore]
    memory: Callable[[Path], MemoryStore]
    runs: Callable[[Path], RunStore]


class PersistenceRegistry:
    def __init__(self) -> None:
        self._backends: dict[str, PersistenceBackend] = {}

    def register(self, backend: PersistenceBackend) -> None:
        if backend.name in self._backends:
            raise ValueError(f"backend {backend.name!r} already registered")
        self._backends[backend.name] = backend

    def get(self, name: str) -> PersistenceBackend:
        try:
            return self._backends[name]
        except KeyError:
            known = ", ".join(sorted(self._backends)) or "none"
            raise BackendUnavailableError(
                f"no persistence backend {name!r} (registered: {known})"
            ) from None

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._backends))


def default_registry() -> PersistenceRegistry:
    """The registry every deployment starts from: memory, file, sqlite."""
    registry = PersistenceRegistry()
    registry.register(PersistenceBackend(
        name="memory",
        durable=False,
        kv=lambda _state_dir: InMemoryKeyValueStore(),
        memory=lambda _state_dir: InMemoryMemoryStore(),
        runs=lambda _state_dir: InMemoryRunStore(),
    ))
    registry.register(PersistenceBackend(
        name="file",
        durable=True,
        kv=lambda state_dir: FileKeyValueStore(state_dir / "kv"),
        # File-backend deployments keep memory/runs on SQLite too: a JSON
        # file per memory record cannot honor ranked recall efficiently,
        # and pretending otherwise would be a fake backend.
        memory=lambda state_dir: SqliteMemoryStore(state_dir / "memory" / "memory.db"),
        runs=lambda state_dir: SqliteRunStore(state_dir / "workflow" / "runs.db"),
    ))
    registry.register(PersistenceBackend(
        name="sqlite",
        durable=True,
        kv=lambda state_dir: SqliteKeyValueStore(state_dir / "kv" / "kv.db"),
        memory=lambda state_dir: SqliteMemoryStore(state_dir / "memory" / "memory.db"),
        runs=lambda state_dir: SqliteRunStore(state_dir / "workflow" / "runs.db"),
    ))
    return registry
