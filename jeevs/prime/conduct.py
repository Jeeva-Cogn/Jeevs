"""Prime's conduct rules, enforced structurally.

"Prime never writes production code / executes specialist work" is not a
behavioral promise — it is made unviolable at both enforcement layers:

1. **Governance**: :class:`PrimeConductPolicy` DENIES any action request in
   which Prime itself is the actor on an implementation verb. Registered at
   Prime's start, evaluated by the same policy engine that judges everyone.
2. **Hooks**: :func:`prime_tool_guard` BLOCKS at ``PRE_TOOL_USE`` if the
   payload names Prime as the actor — the fail-closed pre-action point means
   even a policy-engine bypass cannot get Prime a side effect.

Prime's legitimate actions (planning, delegation, escalation, reporting) are
not on the prohibited list; everything that *does* engineering is.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jeevs.governance import ActionRequest, PolicyDecision, Verdict
from jeevs.hooks import ALLOW, HookDecision, HookResult

PRIME_ACTOR = "prime"

# Implementation verbs Prime may never perform itself. Prefix-matched
# against ActionRequest.action; extending this list is tightening and safe,
# shrinking it is an architecture change.
PROHIBITED_ACTION_PREFIXES: tuple[str, ...] = (
    "tool.",      # any tool execution (shell, file write, network side effects)
    "fs.",        # filesystem mutation
    "vcs.",       # commits, pushes, tags
    "deploy.",    # releases and rollouts
    "db.",        # data manipulation
    "quality.override.",  # gates are never overridden by the coordinator
)


@dataclass(frozen=True, slots=True)
class PrimeConductPolicy:
    """Governance policy: Prime plans and delegates; it never implements."""

    name: str = "prime-conduct"

    def evaluate(self, request: ActionRequest) -> PolicyDecision | None:
        if request.actor.strip().lower() != PRIME_ACTOR:
            return None
        if any(request.action.startswith(p) for p in PROHIBITED_ACTION_PREFIXES):
            return PolicyDecision(
                Verdict.DENY,
                self.name,
                f"Prime may not perform implementation action {request.action!r}; "
                "specialist work belongs to specialist executors",
            )
        return None


def prime_tool_guard(payload: dict[str, Any]) -> HookResult:
    """PRE_TOOL_USE hook: the fail-closed backstop to the policy above."""
    actor = str(payload.get("actor", "")).strip().lower()
    if actor == PRIME_ACTOR:
        return HookResult(
            HookDecision.BLOCK,
            reason="Prime is barred from direct tool use; delegate to a specialist",
        )
    return ALLOW
