"""Context engine — decides what every model call sees.

Public contract: :class:`ContextItem`, :class:`ContextTier`,
:class:`ContextSource`, :class:`ContextAssembler`, :class:`AssembledContext`.
See ``docs/subsystems/context-engine.md`` for the full design.
"""

from jeevs.context.engine import (
    AssembledContext,
    ContextAssembler,
    ContextItem,
    ContextOverflowError,
    ContextQuery,
    ContextSource,
    ContextTier,
)

__all__ = [
    "AssembledContext",
    "ContextAssembler",
    "ContextItem",
    "ContextOverflowError",
    "ContextQuery",
    "ContextSource",
    "ContextTier",
]
