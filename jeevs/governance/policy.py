"""Governance policy engine.

Governance is the OS's authority layer. Every privileged action — a tool
execution, a file write, an outbound network call, a deliverable submission —
is described as an :class:`ActionRequest` and judged by the
:class:`PolicyEngine` before it runs. The engine attaches to the hook system
at the ``PRE_*`` points, so nothing can bypass it without bypassing hooks,
and hooks are the only path to side effects.

Decision model: the engine evaluates registered policies in priority order
and returns the strictest verdict — DENY beats ESCALATE beats ALLOW. ESCALATE
suspends the action and surfaces it to the human operator (through Prime, the
Executive Engineering Director interface, in Phase 2); the OS never converts
an escalation into an autonomous decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Any, Protocol


class RiskLevel(IntEnum):
    """Ordered so thresholds can be compared numerically."""

    LOW = 1        # read-only, workspace-scoped
    MEDIUM = 2     # reversible writes inside the workspace
    HIGH = 3       # hard-to-reverse or outward-facing (push, deploy, publish)
    CRITICAL = 4   # destructive or security-sensitive (delete data, secrets)


class Verdict(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ESCALATE = "escalate"  # requires explicit human approval to proceed

    @property
    def strictness(self) -> int:
        return {"allow": 0, "escalate": 1, "deny": 2}[self.value]


@dataclass(frozen=True, slots=True)
class ActionRequest:
    """A privileged action awaiting judgment.

    ``action`` is a dotted verb (``tool.shell.exec``, ``vcs.push``,
    ``fs.write``); ``risk`` is declared by the requesting subsystem and may be
    raised — never lowered — by policies.
    """

    action: str
    risk: RiskLevel
    actor: str                       # subsystem, workflow step, or (later) agent id
    detail: dict[str, Any] = field(default_factory=dict)
    correlation_id: str | None = None


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    verdict: Verdict
    policy: str                      # name of the deciding policy
    reason: str


class Policy(Protocol):
    """A single governance rule.

    Policies must be pure functions of the request: no side effects, no
    external calls. Returning ``None`` means "no opinion" and defers to the
    other policies.
    """

    @property
    def name(self) -> str: ...

    def evaluate(self, request: ActionRequest) -> PolicyDecision | None: ...


@dataclass(frozen=True, slots=True)
class EscalationThresholdPolicy:
    """Built-in baseline: actions at/above the configured risk threshold

    escalate to the operator. This is the floor every installation gets even
    with no custom policies registered."""

    threshold: RiskLevel
    name: str = "escalation-threshold"

    def evaluate(self, request: ActionRequest) -> PolicyDecision | None:
        if request.risk >= self.threshold:
            return PolicyDecision(
                Verdict.ESCALATE,
                self.name,
                f"risk {request.risk.name} meets escalation threshold "
                f"{self.threshold.name}",
            )
        return None


class PolicyEngine:
    """Evaluates every registered policy and returns the strictest verdict."""

    def __init__(self, policies: list[Policy] | None = None) -> None:
        self._policies: list[Policy] = list(policies or [])

    def add(self, policy: Policy) -> None:
        self._policies.append(policy)

    def decide(self, request: ActionRequest) -> PolicyDecision:
        decision = PolicyDecision(Verdict.ALLOW, "default", "no policy objected")
        for policy in self._policies:
            candidate = policy.evaluate(request)
            if candidate and candidate.verdict.strictness > decision.verdict.strictness:
                decision = candidate
                if decision.verdict is Verdict.DENY:
                    break  # nothing outranks a deny
        return decision
