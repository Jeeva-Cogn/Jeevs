"""Token management engine — budgets, ledger, and compaction thresholds.

Tokens are the OS's unit of spend. The token engine gives every scope of work
an explicit budget, records every model call against it, and raises threshold
events long before hard limits are hit so the context engine can compact and
the router can downshift to cheaper models. Nothing in the OS calls a model
without charging a ledger.

Scopes nest: SESSION contains TASK contains STEP. A charge is recorded at the
step scope and rolls up; exhaustion at any level stops work at that level.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class BudgetScope(StrEnum):
    SESSION = "session"  # one user working session
    TASK = "task"        # one delegated unit of work
    STEP = "step"        # one workflow step


class BudgetExceededError(RuntimeError):
    """Raised when a charge would push a budget past its hard limit."""


@dataclass(slots=True)
class TokenBudget:
    """A spending limit with warn/compact thresholds expressed as fractions."""

    scope: BudgetScope
    scope_id: str
    limit: int
    warn_fraction: float = 0.75
    compact_fraction: float = 0.85
    spent: int = 0

    @property
    def remaining(self) -> int:
        return max(self.limit - self.spent, 0)

    @property
    def utilization(self) -> float:
        return self.spent / self.limit if self.limit else 1.0

    @property
    def warn_reached(self) -> bool:
        return self.utilization >= self.warn_fraction

    @property
    def compact_reached(self) -> bool:
        return self.utilization >= self.compact_fraction


@dataclass(frozen=True, slots=True)
class Charge:
    """One model call's cost, attributed to a step and a model."""

    scope_id: str
    model: str
    input_tokens: int
    output_tokens: int
    purpose: str = ""  # e.g. "context-assembly", "code-generation"

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True)
class ChargeOutcome:
    """What the ledger observed while recording a charge; the caller (or the

    token subsystem wrapper) translates crossings into bus events."""

    budget: TokenBudget
    crossed_warn: bool
    crossed_compact: bool


class TokenLedger:
    """Authoritative record of token spend across all active budgets."""

    def __init__(self) -> None:
        self._budgets: dict[tuple[BudgetScope, str], TokenBudget] = {}
        self._charges: list[Charge] = []

    def open_budget(self, budget: TokenBudget) -> None:
        key = (budget.scope, budget.scope_id)
        if key in self._budgets:
            raise ValueError(f"budget already open for {key}")
        self._budgets[key] = budget

    def close_budget(self, scope: BudgetScope, scope_id: str) -> TokenBudget:
        """Close and return the final budget (for metrics and memory)."""
        return self._budgets.pop((scope, scope_id))

    def get(self, scope: BudgetScope, scope_id: str) -> TokenBudget:
        return self._budgets[(scope, scope_id)]

    def charge(
        self, scope: BudgetScope, scope_id: str, charge: Charge
    ) -> ChargeOutcome:
        """Record ``charge`` against the budget, enforcing the hard limit.

        Raises :class:`BudgetExceededError` if the charge would exceed the
        limit; the caller must not make the model call in that case (charges
        are recorded *before* the call using the router's cost estimate, then
        reconciled after with actuals via a second, delta charge).
        """
        budget = self._budgets[(scope, scope_id)]
        if budget.spent + charge.total > budget.limit:
            raise BudgetExceededError(
                f"{scope.value} {scope_id!r}: charge of {charge.total} exceeds "
                f"remaining {budget.remaining} of {budget.limit}"
            )
        warn_before, compact_before = budget.warn_reached, budget.compact_reached
        budget.spent += charge.total
        self._charges.append(charge)
        return ChargeOutcome(
            budget=budget,
            crossed_warn=budget.warn_reached and not warn_before,
            crossed_compact=budget.compact_reached and not compact_before,
        )

    def spend_by_model(self) -> dict[str, int]:
        """Aggregate spend per model id — the input for routing-efficiency

        metrics and monthly cost review."""
        totals: dict[str, int] = {}
        for charge in self._charges:
            totals[charge.model] = totals.get(charge.model, 0) + charge.total
        return totals
