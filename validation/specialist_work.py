"""Operator-authored specialist work for proving run #1 (Expense Tracker).

Each entry maps a delivery step to the artifacts that step produces. The
code is real and complete; the pipeline verifies it independently (syntax
compilation, security scan, an actual pytest run, and page checks). With a
model provider configured, these artifacts are generated instead of
authored — the seam and the verification are identical either way.
"""

from __future__ import annotations

DOMAIN_PY = '''\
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
'''

STORAGE_PY = '''\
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
    Path(path).write_text(json.dumps(payload, indent=2) + "\\n",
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
'''

CLI_PY = '''\
"""Command-line interface: add, list, report."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from expense_tracker import storage
from expense_tracker.domain import new_expense


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="expense-tracker")
    parser.add_argument("--store", default="expenses.json",
                        help="path of the JSON store")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="record an expense")
    add.add_argument("amount_cents", type=int)
    add.add_argument("category")
    add.add_argument("description")
    add.add_argument("--date", default=date.today().isoformat())

    listing = commands.add_parser("list", help="list expenses")
    listing.add_argument("--category")
    listing.add_argument("--month")

    report = commands.add_parser("report", help="monthly report")
    report.add_argument("month")
    report.add_argument("--budget-cents", type=int)
    return parser


def run(argv: list[str] | None = None) -> str:
    args = build_parser().parse_args(argv)
    store = Path(args.store)
    ledger = storage.load(store)

    if args.command == "add":
        expense = ledger.add(new_expense(
            args.amount_cents, args.category, args.description,
            date.fromisoformat(args.date)))
        storage.save(ledger, store)
        return (f"recorded #{expense.expense_id}: {expense.category} "
                f"{expense.amount_cents}c on {expense.spent_on.isoformat()}")

    if args.command == "list":
        rows = ledger.list(category=args.category, month=args.month)
        return "\\n".join(
            f"#{e.expense_id} {e.spent_on.isoformat()} {e.category} "
            f"{e.amount_cents}c {e.description}"
            for e in rows
        ) or "no expenses recorded"

    if args.budget_cents:
        ledger.set_monthly_budget(args.budget_cents)
    status = ledger.budget_status(args.month)
    breakdown = ledger.category_breakdown(args.month)
    lines = [f"{args.month}: total {status['total_cents']}c"]
    lines.extend(f"  {category}: {cents}c"
                 for category, cents in breakdown.items())
    if status["budget_cents"] is not None:
        verdict = ("OVER BUDGET by " + str(status["overrun_cents"]) + "c"
                   if status["over_budget"] else "within budget")
        lines.append(f"  budget {status['budget_cents']}c — {verdict}")
    return "\\n".join(lines)


if __name__ == "__main__":
    print(run())
'''

INIT_PY = '"""Expense tracker package."""\n'

INDEX_HTML = """\
<!doctype html>
<html>
<head><title>Expense Tracker</title></head>
<body>
<h1>Expense Tracker</h1>
<p>Record expenses, filter by category and month, and watch the budget.</p>
<form action="/expenses" method="post">
  <input name="amount_cents" placeholder="amount (cents)" />
  <input name="category" placeholder="category" />
  <input name="description" placeholder="description" />
  <input name="spent_on" placeholder="YYYY-MM-DD" />
  <button type="submit">Add expense</button>
</form>
<p>Reports: monthly totals, category breakdown, budget status.</p>
</body>
</html>
"""

TESTS_PY = '''\
"""Acceptance tests for the expense tracker (executed by the delivery
pipeline's TESTS review — a real pytest run)."""

from datetime import date
from pathlib import Path

import pytest

from expense_tracker import storage
from expense_tracker.cli import run
from expense_tracker.domain import ExpenseError, Ledger, new_expense


def sample_ledger() -> Ledger:
    ledger = Ledger()
    ledger.add(new_expense(1250, "food", "lunch", date(2026, 7, 1)))
    ledger.add(new_expense(4999, "transport", "train pass", date(2026, 7, 3)))
    ledger.add(new_expense(700, "food", "coffee beans", date(2026, 7, 10)))
    ledger.add(new_expense(2100, "food", "groceries", date(2026, 6, 28)))
    return ledger


def test_validation_rejects_bad_input() -> None:
    with pytest.raises(ExpenseError):
        new_expense(0, "food", "free lunch", date(2026, 7, 1))
    with pytest.raises(ExpenseError):
        new_expense(100, "   ", "mystery", date(2026, 7, 1))


def test_filtering_by_category_and_month() -> None:
    ledger = sample_ledger()
    food_july = ledger.list(category="Food", month="2026-07")
    assert [e.description for e in food_july] == ["lunch", "coffee beans"]
    assert len(ledger.list(month="2026-06")) == 1


def test_monthly_totals_and_breakdown() -> None:
    ledger = sample_ledger()
    assert ledger.monthly_total("2026-07") == 1250 + 4999 + 700
    assert ledger.category_breakdown("2026-07") == {
        "food": 1950, "transport": 4999,
    }


def test_budget_overrun_is_reported() -> None:
    ledger = sample_ledger()
    ledger.set_monthly_budget(5000)
    status = ledger.budget_status("2026-07")
    assert status["over_budget"] is True
    assert status["overrun_cents"] == (1250 + 4999 + 700) - 5000
    assert ledger.budget_status("2026-06")["over_budget"] is False


def test_storage_round_trip(tmp_path: Path) -> None:
    ledger = sample_ledger()
    ledger.set_monthly_budget(9000)
    store = tmp_path / "expenses.json"
    storage.save(ledger, store)
    restored = storage.load(store)
    assert len(restored.expenses) == 4
    assert restored.monthly_budget_cents == 9000
    assert restored.monthly_total("2026-07") == ledger.monthly_total("2026-07")
    # Loading a missing store yields an empty ledger, not an error.
    assert storage.load(tmp_path / "absent.json").expenses == []


def test_cli_add_list_report(tmp_path: Path) -> None:
    store = str(tmp_path / "expenses.json")
    added = run(["--store", store, "add", "1250", "food", "lunch",
                 "--date", "2026-07-01"])
    assert "food 1250c" in added
    listing = run(["--store", store, "list", "--month", "2026-07"])
    assert "lunch" in listing
    report = run(["--store", store, "report", "2026-07",
                  "--budget-cents", "1000"])
    assert "OVER BUDGET by 250c" in report
'''

README_MD = """\
# expense-tracker

A small, dependency-free expense tracker delivered by the Jeevs pipeline.

- Record expenses (amount in cents, category, description, date) with
  validation.
- List and filter by category and month.
- Monthly totals, per-category breakdowns, and budget-overrun reporting.
- JSON file persistence and a command-line interface.
- A web entry page (`web/index.html`).

## Usage

```
python -m expense_tracker.cli add 1250 food "lunch" --date 2026-07-01
python -m expense_tracker.cli list --month 2026-07
python -m expense_tracker.cli report 2026-07 --budget-cents 50000
```

## Tests

`python -m pytest tests` — the same suite the delivery pipeline executed
during its TESTS review.
"""

THREAT_MODEL_MD = """\
# Threat model — expense-tracker

Scope: a local, single-user tool; no network surface, no credentials.

- Input handling: amounts and dates are validated (`ExpenseError` on bad
  input); category is normalized. CLI arguments parse through argparse.
- Data exposure: the JSON store is plaintext by design (local personal
  data); the store path is operator-chosen. Recommendation recorded: keep
  the store out of shared directories.
- Injection surface: none — no SQL, no shell interpolation, no HTML
  rendering of user input (the web page is a static entry form).
- Findings: none blocking.
"""

REVIEW_NOTES_MD = """\
# Final code review — expense-tracker

- Correctness reviewed against R1–R4/T1–T3: covered by the delivered
  modules and exercised by the test suite (6 tests).
- Architecture conformance: domain has no IO; storage isolates
  persistence; CLI composes both — matches the reviewed design.
- Static findings: none.
"""

EXPENSE_TRACKER_WORK: dict[str, dict[str, str]] = {
    "module-domain": {"expense_tracker/domain.py": DOMAIN_PY,
                      "expense_tracker/__init__.py": INIT_PY},
    "module-storage": {"expense_tracker/storage.py": STORAGE_PY},
    "module-api": {"expense_tracker/cli.py": CLI_PY},
    "module-web": {"web/index.html": INDEX_HTML},
    "assurance-tests": {"tests/__init__.py": "",
                        "tests/test_expense_tracker.py": TESTS_PY},
    "assurance-docs": {"README.md": README_MD},
    "assurance-security": {"threat-model.md": THREAT_MODEL_MD},
    "assurance-review": {"review-notes.md": REVIEW_NOTES_MD},
}
