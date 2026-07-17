"""A real 5-field cron matcher — no external dependency.

Supports the standard fields ``minute hour day-of-month month day-of-week``
with ``*``, single values, ranges (``a-b``), steps (``*/n``, ``a-b/n``,
``a/n``), and lists (``a,b,c``). Day-of-week is 0–6 (Sunday=0), and the
POSIX day-of-month / day-of-week OR rule is honoured: when both are
restricted, a match on either fires the job.

This is used by the scheduler to decide when a recurring job is due; it is
deterministic and computes ``next_after`` by scanning forward minute by
minute, which is exact (no approximation).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

_FIELDS = 5
_BOUNDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))


class CronError(ValueError):
    """The cron expression is malformed."""


def _parse_field(field: str, lo: int, hi: int) -> set[int]:
    values: set[int] = set()
    for part in field.split(","):
        base, _, step_s = part.partition("/")
        step = int(step_s) if step_s else 1
        if step < 1:
            raise CronError(f"invalid step in {part!r}")
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a, b = base.split("-", 1)
            start, end = int(a), int(b)
        else:
            value = int(base)
            if step == 1:
                if not lo <= value <= hi:
                    raise CronError(f"value {value} out of range [{lo},{hi}]")
                values.add(value)
                continue
            start, end = value, hi
        if not (lo <= start <= hi and lo <= end <= hi and start <= end):
            raise CronError(f"range {start}-{end} out of [{lo},{hi}] in {part!r}")
        values.update(range(start, end, step) if step > 1
                      else range(start, end + 1))
        if step > 1:
            values.update(v for v in range(start, end + 1) if (v - start) % step == 0)
    return values


@dataclass(frozen=True, slots=True)
class CronExpression:
    minute: frozenset[int]
    hour: frozenset[int]
    dom: frozenset[int]
    month: frozenset[int]
    dow: frozenset[int]
    dom_restricted: bool
    dow_restricted: bool
    source: str

    @classmethod
    def parse(cls, expression: str) -> CronExpression:
        fields = expression.split()
        if len(fields) != _FIELDS:
            raise CronError(
                f"expected {_FIELDS} fields, got {len(fields)}: {expression!r}")
        try:
            parsed = [_parse_field(f, lo, hi)
                      for f, (lo, hi) in zip(fields, _BOUNDS, strict=True)]
        except CronError:
            raise
        except ValueError as exc:
            raise CronError(f"malformed cron field in {expression!r}: {exc}") from exc
        return cls(
            minute=frozenset(parsed[0]), hour=frozenset(parsed[1]),
            dom=frozenset(parsed[2]), month=frozenset(parsed[3]),
            dow=frozenset(parsed[4]),
            dom_restricted=fields[2] != "*", dow_restricted=fields[4] != "*",
            source=expression)

    def matches(self, when: datetime) -> bool:
        if when.minute not in self.minute:
            return False
        if when.hour not in self.hour:
            return False
        if when.month not in self.month:
            return False
        # POSIX day rule: if both dom and dow are restricted, either matches.
        dow = (when.weekday() + 1) % 7          # Python Mon=0 → cron Sun=0
        dom_ok = when.day in self.dom
        dow_ok = dow in self.dow
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        return dom_ok and dow_ok

    def next_after(self, when: datetime) -> datetime:
        """The first minute strictly after ``when`` that matches."""
        candidate = (when.replace(second=0, microsecond=0)
                     + timedelta(minutes=1))
        # A year of minutes is a safe upper bound for any valid expression.
        for _ in range(367 * 24 * 60):
            if self.matches(candidate):
                return candidate
            candidate += timedelta(minutes=1)
        raise CronError(  # pragma: no cover — unreachable for valid expressions
            f"no matching time within a year for {self.source!r}")
