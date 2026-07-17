"""Persistent storage layer — durable backends for the OS store protocols.

Phase 1 defined the persistence *contracts* (:class:`jeevs.memory.MemoryStore`,
:class:`jeevs.workflow.RunStore`) and shipped in-process reference
implementations. This package supplies the durable backends behind the same
protocols, plus one lower-level primitive every control-plane service builds
on:

- :class:`KeyValueStore` — the namespaced key/value contract, with in-memory,
  file, and SQLite backends. Sessions, projects, workspaces, configuration
  versions, API keys, and secrets all persist through it, so swapping the
  backend swaps durability for the whole control plane at one seam.
- :class:`SqliteMemoryStore` / :class:`SqliteRunStore` — drop-in durable
  replacements for the Phase 2 reference stores. Callers cannot tell the
  difference; that is the point of the protocols.
- :class:`PersistenceRegistry` — pluggable backend selection by name.
  ``memory``, ``file``, and ``sqlite`` ship working; PostgreSQL, Redis, and
  object storage register through the same factory seam when their
  environments exist (a registry entry is honest only when its factory
  builds a working store).

Nothing in the frozen OS imports this package; it plugs in from above, at
composition time, exactly like every other Phase 4 layer.
"""

from jeevs.persistence.kv import (
    FileKeyValueStore,
    InMemoryKeyValueStore,
    KeyValueStore,
    SqliteKeyValueStore,
)
from jeevs.persistence.memory import SqliteMemoryStore
from jeevs.persistence.registry import (
    BackendUnavailableError,
    PersistenceBackend,
    PersistenceRegistry,
    default_registry,
)
from jeevs.persistence.runs import SqliteRunStore
from jeevs.persistence.serialization import (
    SerializationError,
    decode_memory_record,
    decode_run,
    encode_memory_record,
    encode_run,
)

__all__ = [
    "BackendUnavailableError",
    "FileKeyValueStore",
    "InMemoryKeyValueStore",
    "KeyValueStore",
    "PersistenceBackend",
    "PersistenceRegistry",
    "SerializationError",
    "SqliteKeyValueStore",
    "SqliteMemoryStore",
    "SqliteRunStore",
    "decode_memory_record",
    "decode_run",
    "default_registry",
    "encode_memory_record",
    "encode_run",
]
