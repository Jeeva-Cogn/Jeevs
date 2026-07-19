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
