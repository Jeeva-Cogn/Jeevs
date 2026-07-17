"""Learning layer — improve routing and planning from what actually happened.

The rule this module lives by: **it never trains a model.** It records
execution outcomes and computes statistics — provider success rates,
routing quality, prompt effectiveness, retry effectiveness — and turns them
into *advisory* recommendations for routing and planning. Nothing is applied
automatically; a recommendation is a suggestion with evidence and a
confidence, exactly like the engineering-intelligence improvement pipeline's
proposals. The frozen router and planner are untouched; a caller may consult
these recommendations, or not.

It reuses the intelligence layer's observations where available
(:meth:`LearningEngine.learn_from_observations` ingests
:class:`jeevs.intelligence.StepObservation`), so learning builds on the same
data the dashboards already collect rather than a parallel record.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from statistics import mean
from typing import Any

# Below this many samples, a statistic is reported but not recommended on —
# honesty about small-sample noise.
MIN_CONFIDENT_SAMPLES = 5


@dataclass(frozen=True, slots=True)
class ExecutionOutcome:
    """One recorded outcome the learning layer aggregates."""

    task_class: str
    model_id: str
    provider: str
    succeeded: bool
    attempts: int
    tokens: int
    duration_seconds: float
    prompt_id: str = ""                 # optional: identifies a prompt variant
    observed_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat())


@dataclass(frozen=True, slots=True)
class Stat:
    """An aggregated statistic with its sample size and confidence."""

    key: str
    samples: int
    success_rate: float
    mean_attempts: float
    mean_tokens: float
    mean_duration_seconds: float

    @property
    def confident(self) -> bool:
        return self.samples >= MIN_CONFIDENT_SAMPLES


@dataclass(frozen=True, slots=True)
class Recommendation:
    """An advisory suggestion — never auto-applied."""

    kind: str                           # "routing" | "retry" | "prompt"
    subject: str                        # what it is about (task class, etc.)
    suggestion: str
    rationale: str
    confidence: str                     # "high" | "low" | "insufficient-data"
    evidence: dict[str, object] = field(default_factory=dict)


class _Accumulator:
    __slots__ = ("succeeded", "total", "attempts", "tokens", "durations")

    def __init__(self) -> None:
        self.succeeded = 0
        self.total = 0
        self.attempts: list[int] = []
        self.tokens: list[int] = []
        self.durations: list[float] = []

    def add(self, outcome: ExecutionOutcome) -> None:
        self.total += 1
        self.succeeded += int(outcome.succeeded)
        self.attempts.append(outcome.attempts)
        self.tokens.append(outcome.tokens)
        self.durations.append(outcome.duration_seconds)

    def stat(self, key: str) -> Stat:
        return Stat(
            key=key, samples=self.total,
            success_rate=round(self.succeeded / self.total, 4) if self.total else 0.0,
            mean_attempts=round(mean(self.attempts), 3) if self.attempts else 0.0,
            mean_tokens=round(mean(self.tokens), 1) if self.tokens else 0.0,
            mean_duration_seconds=round(mean(self.durations), 3)
            if self.durations else 0.0,
        )


class LearningEngine:
    """Records outcomes; answers questions; recommends — never trains."""

    def __init__(self) -> None:
        self._outcomes: list[ExecutionOutcome] = []
        self._by_provider: dict[str, _Accumulator] = defaultdict(_Accumulator)
        self._by_model: dict[str, _Accumulator] = defaultdict(_Accumulator)
        self._by_class_model: dict[tuple[str, str], _Accumulator] = \
            defaultdict(_Accumulator)
        self._by_prompt: dict[str, _Accumulator] = defaultdict(_Accumulator)

    # -- recording --------------------------------------------------------------

    def record(self, outcome: ExecutionOutcome) -> None:
        self._outcomes.append(outcome)
        self._by_provider[outcome.provider].add(outcome)
        self._by_model[outcome.model_id].add(outcome)
        self._by_class_model[(outcome.task_class, outcome.model_id)].add(outcome)
        if outcome.prompt_id:
            self._by_prompt[outcome.prompt_id].add(outcome)

    def learn_from_observations(self, observations: Any) -> int:
        """Ingest intelligence StepObservations as outcomes. Returns count.

        Provider is unknown at the observation level (the observation records
        the model, not which provider served it), so it is left blank —
        honest about what the source actually carries."""
        count = 0
        for obs in getattr(observations, "steps", ()):
            self.record(ExecutionOutcome(
                task_class=obs.task_class, model_id=obs.model_id, provider="",
                succeeded=obs.succeeded, attempts=obs.attempts,
                tokens=obs.tokens_spent, duration_seconds=obs.duration_ms / 1000,
            ))
            count += 1
        return count

    @property
    def sample_count(self) -> int:
        return len(self._outcomes)

    # -- statistics -------------------------------------------------------------

    def provider_success_rates(self) -> list[Stat]:
        return sorted((acc.stat(p) for p, acc in self._by_provider.items()),
                      key=lambda s: s.success_rate)

    def model_success_rates(self) -> list[Stat]:
        return sorted((acc.stat(m) for m, acc in self._by_model.items()),
                      key=lambda s: s.success_rate)

    def routing_quality(self, task_class: str) -> list[Stat]:
        """Per-model stats for a task class, best success rate first."""
        rows = [acc.stat(model)
                for (tc, model), acc in self._by_class_model.items()
                if tc == task_class]
        return sorted(rows, key=lambda s: (s.success_rate, -s.mean_tokens),
                      reverse=True)

    def prompt_effectiveness(self) -> list[Stat]:
        return sorted((acc.stat(p) for p, acc in self._by_prompt.items()),
                      key=lambda s: s.success_rate, reverse=True)

    # -- recommendations (advisory only) ----------------------------------------

    def recommend_routing(self, task_class: str) -> Recommendation:
        """Suggest a model preference order for a task class from observed

        success — advisory. Insufficient data is stated, not guessed."""
        rows = self.routing_quality(task_class)
        confident = [s for s in rows if s.confident]
        if not confident:
            return Recommendation(
                kind="routing", subject=task_class,
                suggestion="keep the current routing",
                rationale="not enough observed executions to recommend a change",
                confidence="insufficient-data",
                evidence={"models_seen": len(rows),
                          "min_samples": MIN_CONFIDENT_SAMPLES})
        best = confident[0]
        order = [s.key for s in confident]
        return Recommendation(
            kind="routing", subject=task_class,
            suggestion=f"prefer {best.key} for {task_class}",
            rationale=(f"{best.key} has the highest observed success rate "
                       f"({best.success_rate:.0%}) over {best.samples} runs"),
            confidence="high",
            evidence={"preference_order": order,
                      "success_rates": {s.key: s.success_rate for s in confident}})

    def recommend_retry(self, task_class: str) -> Recommendation:
        """Suggest retry attempts for a task class from observed attempt

        counts among successes — advisory."""
        rows = self.routing_quality(task_class)
        total = sum(s.samples for s in rows)
        if total < MIN_CONFIDENT_SAMPLES:
            return Recommendation(
                kind="retry", subject=task_class,
                suggestion="keep the current retry policy",
                rationale="not enough observed executions",
                confidence="insufficient-data", evidence={"samples": total})
        # Typical attempts to reach success = mean attempts weighted by samples.
        weighted = sum(s.mean_attempts * s.samples for s in rows) / total
        suggested = max(1, round(weighted))
        return Recommendation(
            kind="retry", subject=task_class,
            suggestion=f"allow ~{suggested} attempt(s) for {task_class}",
            rationale=(f"observed executions reached their outcome in "
                       f"{weighted:.2f} attempts on average"),
            confidence="high",
            evidence={"mean_attempts": round(weighted, 3), "samples": total})

    def recommend_prompt(self) -> Recommendation:
        """Suggest the most effective prompt variant seen — advisory."""
        rows = [s for s in self.prompt_effectiveness() if s.confident]
        if not rows:
            return Recommendation(
                kind="prompt", subject="prompt-variants",
                suggestion="no prompt recommendation",
                rationale="no prompt variant has enough labelled executions",
                confidence="insufficient-data", evidence={})
        best = rows[0]
        return Recommendation(
            kind="prompt", subject="prompt-variants",
            suggestion=f"prefer prompt {best.key!r}",
            rationale=(f"prompt {best.key!r} succeeded {best.success_rate:.0%} "
                       f"of the time over {best.samples} runs"),
            confidence="high",
            evidence={"success_rates": {s.key: s.success_rate for s in rows}})

    def summary(self) -> dict[str, object]:
        return {
            "samples": self.sample_count,
            "providers": [s.key for s in self.provider_success_rates()],
            "models": [s.key for s in self.model_success_rates()],
            "note": "advisory statistics only; no model is trained and nothing "
                    "is applied automatically",
        }
