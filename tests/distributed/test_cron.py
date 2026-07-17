"""The cron matcher: fields, ranges, steps, lists, and next_after."""

from datetime import UTC, datetime

import pytest

from jeevs.distributed import CronError, CronExpression


def dt(y=2026, mo=1, d=1, h=0, mi=0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=UTC)


def test_every_minute() -> None:
    expr = CronExpression.parse("* * * * *")
    assert expr.matches(dt(h=3, mi=17))


def test_specific_time() -> None:
    expr = CronExpression.parse("30 9 * * *")       # 09:30 daily
    assert expr.matches(dt(h=9, mi=30))
    assert not expr.matches(dt(h=9, mi=31))
    assert not expr.matches(dt(h=10, mi=30))


def test_step() -> None:
    expr = CronExpression.parse("*/15 * * * *")     # every 15 minutes
    assert expr.matches(dt(mi=0))
    assert expr.matches(dt(mi=15))
    assert expr.matches(dt(mi=45))
    assert not expr.matches(dt(mi=10))


def test_range_and_list() -> None:
    expr = CronExpression.parse("0 9-17 * * 1,5")   # hourly 9-17 on Mon & Fri
    # 2026-01-05 is a Monday.
    assert expr.matches(dt(2026, 1, 5, 9, 0))
    assert expr.matches(dt(2026, 1, 5, 17, 0))
    assert not expr.matches(dt(2026, 1, 5, 18, 0))
    # 2026-01-06 is a Tuesday → no match.
    assert not expr.matches(dt(2026, 1, 6, 9, 0))


def test_range_step() -> None:
    expr = CronExpression.parse("0-30/10 * * * *")  # 0,10,20,30
    for mi in (0, 10, 20, 30):
        assert expr.matches(dt(mi=mi))
    assert not expr.matches(dt(mi=5))


def test_dom_dow_or_rule() -> None:
    # When both dom and dow are restricted, either matches (POSIX).
    expr = CronExpression.parse("0 0 1 * 1")        # 1st of month OR Monday
    assert expr.matches(dt(2026, 3, 1))             # the 1st (a Sunday)
    assert expr.matches(dt(2026, 3, 2))             # a Monday
    assert not expr.matches(dt(2026, 3, 3))         # neither


def test_next_after() -> None:
    expr = CronExpression.parse("0 9 * * *")        # 09:00 daily
    nxt = expr.next_after(dt(h=8, mi=0))
    assert nxt == dt(h=9, mi=0)
    # From 09:00, next is tomorrow.
    nxt2 = expr.next_after(dt(h=9, mi=0))
    assert nxt2 == dt(d=2, h=9, mi=0)


def test_invalid_expressions() -> None:
    with pytest.raises(CronError):
        CronExpression.parse("* * * *")             # too few fields
    with pytest.raises(CronError):
        CronExpression.parse("99 * * * *")          # minute out of range
    with pytest.raises(CronError):
        CronExpression.parse("* * * * 1-2-3")       # malformed range
