"""JSON file persistence for the expense ledger."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from expense_tracker.domain import Expense, Ledger


def save(ledger: Ledger, path: Path | str) -> None:
    payload = {
        "monthly_budget_cents": ledger.monthly_budget_cents,
        "expenses": [
            {"expense_id": e.expense_id, "amount_cents": e.amount_cents,
             "category": e.category, "description": e.description,
             "spent_on": e.spent_on.isoformat()}
            for e in ledger.expenses
        ],
    }
    Path(path).write_text(json.dumps(payload, indent=2) + "\n",
                          encoding="utf-8")


def load(path: Path | str) -> Ledger:
    path = Path(path)
    if not path.exists():
        return Ledger()
    data = json.loads(path.read_text(encoding="utf-8"))
    ledger = Ledger([
        Expense(expense_id=int(row["expense_id"]),
                amount_cents=int(row["amount_cents"]),
                category=str(row["category"]),
                description=str(row["description"]),
                spent_on=date.fromisoformat(row["spent_on"]))
        for row in data.get("expenses", [])
    ])
    budget = data.get("monthly_budget_cents")
    if budget is not None:
        ledger.monthly_budget_cents = int(budget)
    return ledger
