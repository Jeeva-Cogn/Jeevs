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
