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
        return "\n".join(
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
    return "\n".join(lines)


if __name__ == "__main__":
    print(run())
