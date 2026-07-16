"""Hook system — synchronous interception around privileged actions.

Public contract: :class:`HookPoint`, :class:`HookResult`,
:class:`HookRegistry`, and the ``ALLOW`` shorthand.
See ``docs/subsystems/hook-system.md`` for the full design.
"""

from jeevs.hooks.registry import (
    ALLOW,
    FAIL_CLOSED_POINTS,
    ChainOutcome,
    Hook,
    HookDecision,
    HookPoint,
    HookRegistry,
    HookResult,
)

__all__ = [
    "ALLOW",
    "FAIL_CLOSED_POINTS",
    "ChainOutcome",
    "Hook",
    "HookDecision",
    "HookPoint",
    "HookRegistry",
    "HookResult",
]
