"""Context engine — assembles the working set for every model call.

The context engine decides *what the model sees*. It pulls candidate items
from registered sources (task state, memory, knowledge, code excerpts,
conversation history), scores them for relevance, and packs the best set that
fits the token envelope the token engine grants. Assembly runs inside the
``PRE_CONTEXT_ASSEMBLY`` / ``POST_CONTEXT_ASSEMBLY`` hook points so plugins
and governance can inject or strip items.

Packing rules, in order:

1. ``PINNED`` items are always included and never compacted (task
   instructions, governance constraints, active file being edited).
2. Remaining items are sorted by ``relevance`` (descending) and greedily
   packed until the budget is filled.
3. Items scoring below the configured ``min_relevance`` are dropped even if
   space remains — irrelevant context is worse than absent context.
4. If pinned items alone exceed the envelope, assembly fails loudly; the
   workflow engine must split the step rather than let the OS silently
   truncate instructions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class ContextTier(StrEnum):
    PINNED = "pinned"          # never dropped, never compacted
    PRIORITY = "priority"      # dropped only under extreme pressure
    STANDARD = "standard"      # normal relevance-ranked pool
    OPPORTUNISTIC = "opportunistic"  # included only if space is left over


@dataclass(frozen=True, slots=True)
class ContextItem:
    """One candidate unit of context.

    ``token_count`` is the source's own estimate (sources know their content);
    the assembler trusts it for packing and the token engine reconciles
    actuals after the call. ``provenance`` records where the item came from so
    verification can trace any model claim back to its inputs.
    """

    key: str                    # stable identity, e.g. "memory:decision:142"
    content: str
    token_count: int
    tier: ContextTier
    relevance: float            # 0.0–1.0, from the producing source
    provenance: str             # source name + locator


@dataclass(frozen=True, slots=True)
class ContextQuery:
    """What the caller is about to ask the model to do."""

    purpose: str                # e.g. "implement-step", "review-diff"
    description: str            # natural-language statement of the step
    correlation_id: str | None = None


class ContextSource(Protocol):
    """A producer of candidate context items.

    Memory, knowledge, workflow state, and plugins all implement this. A
    source returns *candidates*; only the assembler decides inclusion.
    """

    @property
    def name(self) -> str: ...

    async def collect(self, query: ContextQuery) -> list[ContextItem]: ...


@dataclass(frozen=True, slots=True)
class AssembledContext:
    """The final packed working set handed to the model call."""

    items: tuple[ContextItem, ...]
    total_tokens: int
    budget_tokens: int
    dropped: tuple[str, ...] = ()   # keys of candidates that did not fit


class ContextOverflowError(RuntimeError):
    """Pinned items alone exceed the envelope; the step must be split."""


class ContextAssembler:
    """Reference packing implementation over registered sources."""

    def __init__(self, min_relevance: float = 0.35) -> None:
        self._sources: list[ContextSource] = []
        self.min_relevance = min_relevance

    def add_source(self, source: ContextSource) -> None:
        self._sources.append(source)

    async def assemble(self, query: ContextQuery, budget_tokens: int) -> AssembledContext:
        candidates: list[ContextItem] = []
        for source in self._sources:
            candidates.extend(await source.collect(query))

        pinned = [c for c in candidates if c.tier is ContextTier.PINNED]
        pinned_tokens = sum(c.token_count for c in pinned)
        if pinned_tokens > budget_tokens:
            raise ContextOverflowError(
                f"pinned context ({pinned_tokens} tokens) exceeds budget "
                f"({budget_tokens}); split the step"
            )

        # Rank the non-pinned pool: tier first, then relevance.
        tier_rank = {
            ContextTier.PRIORITY: 0,
            ContextTier.STANDARD: 1,
            ContextTier.OPPORTUNISTIC: 2,
        }
        pool = sorted(
            (c for c in candidates if c.tier is not ContextTier.PINNED),
            key=lambda c: (tier_rank[c.tier], -c.relevance),
        )

        packed = list(pinned)
        used = pinned_tokens
        dropped: list[str] = []
        for item in pool:
            if item.relevance < self.min_relevance:
                dropped.append(item.key)
                continue
            if used + item.token_count <= budget_tokens:
                packed.append(item)
                used += item.token_count
            else:
                dropped.append(item.key)

        return AssembledContext(
            items=tuple(packed),
            total_tokens=used,
            budget_tokens=budget_tokens,
            dropped=tuple(dropped),
        )
