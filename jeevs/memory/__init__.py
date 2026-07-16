"""Memory engine — episodic, semantic, and procedural memory.

Public contract: :class:`MemoryKind`, :class:`MemoryRecord`,
:class:`MemoryQuery`, the :class:`MemoryStore` protocol, and
:class:`ConsolidationReport`.
See ``docs/subsystems/memory-engine.md`` for the full design.
"""

from jeevs.memory.engine import (
    ConsolidationReport,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    MemoryStore,
)
from jeevs.memory.stores import InMemoryMemoryStore

__all__ = [
    "ConsolidationReport",
    "InMemoryMemoryStore",
    "MemoryKind",
    "MemoryQuery",
    "MemoryRecord",
    "MemoryStore",
]
