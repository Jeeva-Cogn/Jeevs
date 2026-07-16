"""Analytics engine — the questions, answered from observations.

Every method computes from the observation store, plugin health, or the
skill library; nothing here estimates, guesses, or controls. Answers are
sorted worst-first, because the point of analytics is the next decision.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from jeevs.intelligence.records import BudgetKind, ObservationStore
from jeevs.plugins.health import HealthTracker
from jeevs.routing import DEFAULT_PROFILES
from jeevs.skills import SkillLibrary

_RULE_ID = re.compile(r"\b([A-Z]{2,6}-\d{1,3})\b")


class AnalyticsEngine:
    def __init__(self, store: ObservationStore,
                 health: HealthTracker | None = None,
                 library: SkillLibrary | None = None) -> None:
        self._store = store
        self._health = health
        self._library = library

    # -- token / cost ---------------------------------------------------------

    def token_consumers(self) -> list[tuple[str, int]]:
        """Which specialist consumes the most tokens?"""
        totals: Counter[str] = Counter()
        for step in self._store.steps:
            totals[step.specialist_id] += step.tokens_spent
        return totals.most_common()

    def cost_by_directive(self) -> list[tuple[str, float]]:
        """Which workflows consume the highest cost (tokens × model tier)?"""
        costs: dict[str, float] = defaultdict(float)
        for step in self._store.steps:
            profile = DEFAULT_PROFILES.get(step.model_id)
            tier = profile.cost_tier if profile else 1
            costs[step.directive_id] += step.tokens_spent * tier
        return sorted(costs.items(), key=lambda kv: kv[1], reverse=True)

    def model_usage(self) -> list[tuple[str, int]]:
        totals: Counter[str] = Counter()
        for step in self._store.steps:
            totals[step.model_id] += step.tokens_spent
        return totals.most_common()

    # -- latency / reliability ---------------------------------------------------

    def slowest_directives(self) -> list[tuple[str, float]]:
        """Which workflows are slowest (total step duration)?"""
        return sorted(
            ((d.directive_id, d.duration_ms) for d in self._store.directives),
            key=lambda kv: kv[1], reverse=True,
        )

    def budget_exceedances(self, kind: BudgetKind | None = None) -> list[tuple[str, str, float]]:
        """Which budgets are consistently exceeded (specialist, kind, util)?"""
        rows = []
        for step in self._store.steps:
            for reading in step.budgets:
                if kind is not None and reading.kind is not kind:
                    continue
                # Exceeded means over the limit; consuming exactly the
                # allowance is full utilization, not a violation.
                if reading.exceeded:
                    rows.append((step.specialist_id, reading.kind.value,
                                 round(reading.utilization, 3)))
        return sorted(rows, key=lambda r: r[2], reverse=True)

    # -- quality / verification -----------------------------------------------------

    def gate_rejections(self) -> list[tuple[str, int]]:
        """Which verification gates reject work most frequently?"""
        totals: Counter[str] = Counter()
        for step in self._store.steps:
            if step.gate_passed is False:
                totals[step.gate] += 1
        return totals.most_common()

    def standards_violations(self) -> list[tuple[str, int]]:
        """Which standards generate the most violations (rule ids cited in

        failure reasons)?"""
        totals: Counter[str] = Counter()
        for step in self._store.steps:
            for rule in _RULE_ID.findall(step.failure_reason):
                totals[rule] += 1
        return totals.most_common()

    def clarification_rate(self) -> float:
        """Which fraction of directives required clarification?"""
        directives = self._store.directives
        if not directives:
            return 0.0
        return sum(d.clarifications for d in directives) / len(directives)

    def verification_failures_by_directive(self) -> list[tuple[str, int]]:
        return sorted(
            ((d.directive_id, d.verification_failures) for d in self._store.directives),
            key=lambda kv: kv[1], reverse=True,
        )

    # -- collaboration ---------------------------------------------------------------

    def collaboration_pairs(self) -> list[tuple[tuple[str, str], int]]:
        """Which specialists collaborate most (co-occurrence per directive)?"""
        totals: Counter[tuple[str, str]] = Counter()
        by_directive: dict[str, set[str]] = defaultdict(set)
        for step in self._store.steps:
            by_directive[step.directive_id].add(step.specialist_id)
        for members in by_directive.values():
            ordered = sorted(members)
            for i, a in enumerate(ordered):
                for b in ordered[i + 1:]:
                    totals[(a, b)] += 1
        return totals.most_common()

    # -- skills / plugins ---------------------------------------------------------------

    def skill_usage(self) -> list[tuple[str, int]]:
        totals: Counter[str] = Counter()
        for step in self._store.steps:
            for skill in step.skills_consumed:
                totals[skill] += 1
        return totals.most_common()

    def unused_skills(self) -> tuple[str, ...]:
        """Which skills are never consumed (candidates for review, or

        evidence the work mix hasn't reached them yet)?"""
        if self._library is None:
            return ()
        used = {s for step in self._store.steps for s in step.skills_consumed}
        return tuple(sorted(
            p.skill_id for p in self._library.active() if p.skill_id not in used
        ))

    def outdated_skills(self) -> tuple[str, ...]:
        """Deprecated skills still referenced by observations."""
        if self._library is None:
            return ()
        deprecated = {p.skill_id for p in self._library.deprecated()}
        used = {s for step in self._store.steps for s in step.skills_consumed}
        return tuple(sorted(deprecated & used))

    def plugin_failures(self) -> list[tuple[str, int]]:
        """Which plugins fail most often (from the health tracker)?"""
        if self._health is None:
            return []
        rows = [
            (plugin_id, data["failures"])
            for plugin_id, data in self._health.snapshot().items()
        ]
        return sorted(rows, key=lambda kv: kv[1], reverse=True)

    # -- context ----------------------------------------------------------------------------

    def context_reuse(self) -> dict[str, float]:
        """How much consumed context is reused method (skills) versus

        one-off: the reuse signal available today. Finer-grained item-level
        reuse requires assembly inventories (a context-engine Phase 3
        signal) and is computed here the day they are ingested."""
        steps = self._store.steps
        if not steps:
            return {"skill_backed_steps": 0.0}
        backed = sum(1 for s in steps if s.skills_consumed)
        return {"skill_backed_steps": backed / len(steps)}
