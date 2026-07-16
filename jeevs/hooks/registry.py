"""Hook system — interception points around privileged actions.

Hooks are the OS's synchronous control mechanism, complementary to events:
an event *reports* something that already happened; a hook *participates in*
something that is about to happen and can block or modify it. Governance
policies, quality gates, token guards, and plugin extensions all attach to
the same hook points, which keeps every privileged action interceptable in
exactly one place.

Execution contract:

- Hooks at a point run in ascending ``priority`` order (lower = earlier).
- The first :class:`HookDecision.BLOCK` stops the chain and vetoes the action.
- ``MODIFY`` replaces the action payload for all later hooks and the action
  itself.
- Hook exceptions are treated as ``BLOCK`` for pre-action points (fail
  closed) and logged-and-ignored for post-action points (fail open) —
  observation must never corrupt completed work.
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

logger = logging.getLogger("jeevs.hooks")


class HookPoint(StrEnum):
    """Canonical interception points. Extensions may not invent new ones —

    new points are an architecture change and land here, so the complete
    interception surface of the OS stays auditable in a single enum.
    """

    # Around every model invocation (routing has already chosen the model).
    PRE_MODEL_CALL = "pre_model_call"
    POST_MODEL_CALL = "post_model_call"

    # Around every tool/side-effect execution (file write, shell, network).
    PRE_TOOL_USE = "pre_tool_use"
    POST_TOOL_USE = "post_tool_use"

    # Around workflow step transitions.
    PRE_STEP = "pre_step"
    POST_STEP = "post_step"

    # Around context assembly (inject/strip context items).
    PRE_CONTEXT_ASSEMBLY = "pre_context_assembly"
    POST_CONTEXT_ASSEMBLY = "post_context_assembly"

    # Around memory writes (redaction, retention policy).
    PRE_MEMORY_WRITE = "pre_memory_write"

    # Around deliverable submission (quality gates attach here).
    PRE_SUBMIT = "pre_submit"


# Pre-action points fail closed; everything else fails open.
FAIL_CLOSED_POINTS: frozenset[HookPoint] = frozenset(
    {
        HookPoint.PRE_MODEL_CALL,
        HookPoint.PRE_TOOL_USE,
        HookPoint.PRE_STEP,
        HookPoint.PRE_MEMORY_WRITE,
        HookPoint.PRE_SUBMIT,
    }
)


class HookDecision(StrEnum):
    ALLOW = "allow"    # proceed unchanged
    MODIFY = "modify"  # proceed with the returned payload
    BLOCK = "block"    # veto the action; reason is surfaced to the caller


@dataclass(frozen=True, slots=True)
class HookResult:
    decision: HookDecision
    payload: dict[str, Any] | None = None  # required when decision is MODIFY
    reason: str = ""                       # required when decision is BLOCK


ALLOW = HookResult(HookDecision.ALLOW)

Hook = Callable[[dict[str, Any]], HookResult] | Callable[[dict[str, Any]], Awaitable[HookResult]]


@dataclass(order=True)
class _Registration:
    priority: int
    sequence: int  # tie-breaker: registration order is deterministic
    hook: Hook = field(compare=False)
    owner: str = field(compare=False, default="core")


@dataclass(frozen=True, slots=True)
class ChainOutcome:
    """Result of running a full hook chain for one action."""

    allowed: bool
    payload: dict[str, Any]
    blocked_by: str | None = None
    reason: str = ""


class HookRegistry:
    """Registry and executor for all hook points in the OS."""

    def __init__(self) -> None:
        self._hooks: dict[HookPoint, list[_Registration]] = {p: [] for p in HookPoint}
        self._sequence = 0

    def register(
        self, point: HookPoint, hook: Hook, *, priority: int = 100, owner: str = "core"
    ) -> Callable[[], None]:
        """Attach ``hook`` at ``point``. Returns a detach callable.

        ``owner`` identifies the registering component (subsystem name or
        plugin id) so blocks are attributable and plugin unload can detach
        every hook it registered.
        """
        registration = _Registration(priority, self._sequence, hook, owner)
        self._sequence += 1
        self._hooks[point].append(registration)
        self._hooks[point].sort()

        def detach() -> None:
            try:
                self._hooks[point].remove(registration)
            except ValueError:
                pass

        return detach

    def detach_owner(self, owner: str) -> int:
        """Remove every hook registered by ``owner``; returns count removed."""
        removed = 0
        for point in HookPoint:
            before = len(self._hooks[point])
            self._hooks[point] = [r for r in self._hooks[point] if r.owner != owner]
            removed += before - len(self._hooks[point])
        return removed

    async def run(self, point: HookPoint, payload: dict[str, Any]) -> ChainOutcome:
        """Execute the hook chain at ``point`` over ``payload``."""
        current = dict(payload)
        for registration in list(self._hooks[point]):
            try:
                result = registration.hook(current)
                if inspect.isawaitable(result):
                    result = await result
            except Exception:
                logger.exception("hook from %s failed at %s", registration.owner, point)
                if point in FAIL_CLOSED_POINTS:
                    return ChainOutcome(
                        allowed=False,
                        payload=current,
                        blocked_by=registration.owner,
                        reason="hook raised; pre-action points fail closed",
                    )
                continue
            if result.decision is HookDecision.BLOCK:
                return ChainOutcome(
                    allowed=False,
                    payload=current,
                    blocked_by=registration.owner,
                    reason=result.reason,
                )
            if result.decision is HookDecision.MODIFY and result.payload is not None:
                current = result.payload
        return ChainOutcome(allowed=True, payload=current)
