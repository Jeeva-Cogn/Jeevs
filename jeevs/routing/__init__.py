"""Model routing system — task class → model with fallback chains.

Public contract: :class:`TaskClass`, :class:`ModelProfile`,
:class:`RoutingRule`, :class:`ModelRouter`, :class:`RoutingDecision`.
See ``docs/subsystems/model-routing.md`` for the full design.
"""

from jeevs.routing.engine import (
    DEFAULT_PROFILES,
    DEFAULT_RULES,
    ModelProfile,
    ModelRouter,
    NoRouteError,
    RoutingDecision,
    RoutingRequest,
    RoutingRule,
    TaskClass,
)

__all__ = [
    "DEFAULT_PROFILES",
    "DEFAULT_RULES",
    "ModelProfile",
    "ModelRouter",
    "NoRouteError",
    "RoutingDecision",
    "RoutingRequest",
    "RoutingRule",
    "TaskClass",
]
