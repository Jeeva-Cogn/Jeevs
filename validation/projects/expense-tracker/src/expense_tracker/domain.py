"""Expense tracker domain: expenses, filtering, totals, budgets."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import date


class ExpenseError(ValueError):
    """Invalid expense input (non-positive amount, blank category)."""


_ids = itertools.count(1)


@dataclass(frozen=True, slots=True)
class Expense:
    amount_cents: int
    category: str
    description: str
    spent_on: date
    expense_id: int = field(default_factory=lambda: next(_ids))

    def month(self) -> str:
        return self.spent_on.strftime("%Y-%m")


def new_expense(amount_cents: int, category: str, description: str,
                spent_on: date) -> Expense:
    if amount_cents <= 0:
        raise ExpenseError("amount must be positive (in cents)")
    if not category.strip():
        raise ExpenseError("category must not be blank")
    return Expense(amount_cents=amount_cents, category=category.strip().lower(),
                   description=description.strip(), spent_on=spent_on)


class Ledger:
    """The in-memory book of expenses with query operations."""

    def __init__(self, expenses: list[Expense] | None = None) -> None:
        self.expenses: list[Expense] = list(expenses or [])
        self.monthly_budget_cents: int | None = None

    def add(self, expense: Expense) -> Expense:
        self.expenses.append(expense)
        return expense

    def list(self, *, category: str | None = None,
             month: str | None = None) -> list[Expense]:
        found = self.expenses
        if category is not None:
            found = [e for e in found if e.category == category.lower()]
        if month is not None:
            found = [e for e in found if e.month() == month]
        return sorted(found, key=lambda e: (e.spent_on, e.expense_id))

    def monthly_total(self, month: str) -> int:
        return sum(e.amount_cents for e in self.expenses if e.month() == month)

    def category_breakdown(self, month: str) -> dict[str, int]:
        breakdown: dict[str, int] = {}
        for expense in self.expenses:
            if expense.month() == month:
                breakdown[expense.category] = (
                    breakdown.get(expense.category, 0) + expense.amount_cents
                )
        return dict(sorted(breakdown.items()))

    def set_monthly_budget(self, budget_cents: int) -> None:
        if budget_cents <= 0:
            raise ExpenseError("budget must be positive (in cents)")
        self.monthly_budget_cents = budget_cents

    def budget_status(self, month: str) -> dict[str, object]:
        """The month's spend against the budget; honest when no budget set."""
        total = self.monthly_total(month)
        if self.monthly_budget_cents is None:
            return {"month": month, "total_cents": total, "budget_cents": None,
                    "over_budget": False, "note": "no budget configured"}
        over = total > self.monthly_budget_cents
        return {"month": month, "total_cents": total,
                "budget_cents": self.monthly_budget_cents,
                "over_budget": over,
                "overrun_cents": max(0, total - self.monthly_budget_cents)}
