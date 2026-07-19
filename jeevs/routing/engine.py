"""Model routing system — task class → model, with fallback chains.

Routing separates *what kind of thinking a step needs* from *which model
provides it*. Workflow steps declare a :class:`TaskClass`; the router owns
the mapping to concrete model ids, so upgrading models or rebalancing cost is
a one-file change that never touches workflow definitions.

Selection order:

1. Find the routing rule for the task class.
2. Reject candidates whose context window cannot hold the assembled context.
3. Reject candidates the token engine says the budget cannot afford.
4. Take the first surviving candidate; on runtime failure (rate limit,
   overload), advance down the rule's fallback chain up to the configured
   depth and emit ``routing.model.fallback``.

The default table below uses the Anthropic model family current at the time
of writing; installations override it via ``ModelRouter.set_rule`` (typically
from a plugin) rather than editing workflow code.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class TaskClass(StrEnum):
    """What kind of cognitive work a step demands."""

    DEEP_REASONING = "deep_reasoning"      # architecture, hard debugging, design
    CODE_GENERATION = "code_generation"    # implementing well-specified changes
    CODE_REVIEW = "code_review"            # judging diffs against standards
    SUMMARIZATION = "summarization"        # compaction, digests, extraction
    CLASSIFICATION = "classification"      # labeling, triage, small decisions
    CONVERSATION = "conversation"          # user-facing dialogue (Prime, Phase 2)


@dataclass(frozen=True, slots=True)
class ModelProfile:
    """Operationally relevant facts about one model id.

    ``cost_tier`` is a relative ordinal (1 = cheapest) used for downshift
    decisions under budget pressure; exact pricing lives outside the OS and
    changes too often to hard-code.
    """

    model_id: str
    context_window: int
    max_output: int
    cost_tier: int
    supports_tools: bool = True


@dataclass(frozen=True, slots=True)
class RoutingRule:
    """Preferred model plus ordered fallbacks for one task class."""

    task_class: TaskClass
    primary: str
    fallbacks: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RoutingRequest:
    task_class: TaskClass
    context_tokens: int            # size of the assembled context
    remaining_budget: int          # from the token engine
    expected_output: int = 8_000


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    model: ModelProfile
    rule: RoutingRule
    was_fallback: bool
    reason: str


class NoRouteError(RuntimeError):
    """No candidate model satisfies the request's constraints."""


# Reference profiles for the current Anthropic family. Windows/outputs are
# conservative operational values; installations should keep these in sync
# with the provider's published limits via configuration or a plugin.
DEFAULT_PROFILES: dict[str, ModelProfile] = {
    p.model_id: p
    for p in (
        ModelProfile("claude-fable-5", context_window=200_000, max_output=64_000, cost_tier=4),
        ModelProfile("claude-opus-4-8", context_window=200_000, max_output=32_000, cost_tier=3),
        ModelProfile("claude-sonnet-5", context_window=200_000, max_output=64_000, cost_tier=2),
        ModelProfile(
            "claude-haiku-4-5-20251001", context_window=200_000, max_output=8_192, cost_tier=1
        ),
    )
}

DEFAULT_RULES: dict[TaskClass, RoutingRule] = {
    TaskClass.DEEP_REASONING: RoutingRule(
        TaskClass.DEEP_REASONING, "claude-fable-5", ("claude-opus-4-8", "claude-sonnet-5")
    ),
    TaskClass.CODE_GENERATION: RoutingRule(
        TaskClass.CODE_GENERATION, "claude-sonnet-5", ("claude-opus-4-8",)
    ),
    TaskClass.CODE_REVIEW: RoutingRule(
        TaskClass.CODE_REVIEW, "claude-sonnet-5", ("claude-opus-4-8",)
    ),
    TaskClass.SUMMARIZATION: RoutingRule(
        TaskClass.SUMMARIZATION, "claude-haiku-4-5-20251001", ("claude-sonnet-5",)
    ),
    TaskClass.CLASSIFICATION: RoutingRule(
        TaskClass.CLASSIFICATION, "claude-haiku-4-5-20251001", ("claude-sonnet-5",)
    ),
    TaskClass.CONVERSATION: RoutingRule(
        TaskClass.CONVERSATION, "claude-fable-5", ("claude-sonnet-5",)
    ),
}


class ModelRouter:
    """Resolves routing requests against the rule table and profiles."""

    def __init__(
        self,
        profiles: dict[str, ModelProfile] | None = None,
        rules: dict[TaskClass, RoutingRule] | None = None,
        max_fallback_depth: int = 2,
    ) -> None:
        self._profiles = dict(profiles or DEFAULT_PROFILES)
        self._rules = dict(rules or DEFAULT_RULES)
        self.max_fallback_depth = max_fallback_depth

    def set_rule(self, rule: RoutingRule) -> None:
        self._rules[rule.task_class] = rule

    def register_profile(self, profile: ModelProfile) -> None:
        self._profiles[profile.model_id] = profile

    def _fits(self, profile: ModelProfile, request: RoutingRequest) -> str | None:
        """Return a rejection reason, or None if the model fits."""
        needed = request.context_tokens + request.expected_output
        if needed > profile.context_window:
            return f"needs {needed} tokens; window is {profile.context_window}"
        if needed > request.remaining_budget:
            return f"needs {needed} tokens; budget remaining is {request.remaining_budget}"
        return None

    def route(self, request: RoutingRequest, *,
              skip: frozenset[str] = frozenset()) -> RoutingDecision:
        """Pick a model for ``request``; ``skip`` holds model ids that already

        failed at runtime, so retries walk down the fallback chain."""
        rule = self._rules[request.task_class]
        chain = (rule.primary, *rule.fallbacks[: self.max_fallback_depth])
        rejections: list[str] = []
        for index, model_id in enumerate(chain):
            if model_id in skip:
                rejections.append(f"{model_id}: failed earlier in this request")
                continue
            profile = self._profiles.get(model_id)
            if profile is None:
                rejections.append(f"{model_id}: no registered profile")
                continue
            rejection = self._fits(profile, request)
            if rejection:
                rejections.append(f"{model_id}: {rejection}")
                continue
            return RoutingDecision(
                model=profile,
                rule=rule,
                was_fallback=index > 0,
                reason="primary" if index == 0 else f"fallback #{index}",
            )
        raise NoRouteError(
            f"no model can serve {request.task_class.value}: " + "; ".join(rejections)
        )
