"""Cost estimation — token counts × published per-model rates.

Rates ship only where they are published and current: the Anthropic table
below (per million tokens, USD, from Anthropic's published pricing, cached
2026-06-24). Other providers' rates vary by account and deployment, so they
are *configured*, not fabricated — :func:`estimate_cost` answers ``None``
for a model without a known rate, and callers surface "unknown" instead of
a made-up number.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelPricing:
    input_per_mtok: float              # USD per 1M input tokens
    output_per_mtok: float             # USD per 1M output tokens


# Anthropic published pricing (cached 2026-06-24). claude-sonnet-5 has
# introductory pricing ($2.00/$10.00) through 2026-08-31; the table carries
# the standard rate so estimates never undercharge after the window closes.
ANTHROPIC_PRICING: dict[str, ModelPricing] = {
    "claude-fable-5": ModelPricing(10.00, 50.00),
    "claude-opus-4-8": ModelPricing(5.00, 25.00),
    "claude-opus-4-7": ModelPricing(5.00, 25.00),
    "claude-opus-4-6": ModelPricing(5.00, 25.00),
    "claude-sonnet-5": ModelPricing(3.00, 15.00),
    "claude-sonnet-4-6": ModelPricing(3.00, 15.00),
    "claude-haiku-4-5": ModelPricing(1.00, 5.00),
    "claude-haiku-4-5-20251001": ModelPricing(1.00, 5.00),
}


@dataclass(frozen=True, slots=True)
class CostEstimate:
    model_id: str
    input_tokens: int
    output_tokens: int
    input_cost: float                  # USD
    output_cost: float                 # USD

    @property
    def total(self) -> float:
        return self.input_cost + self.output_cost


def estimate_cost(rates: dict[str, ModelPricing], model_id: str,
                  input_tokens: int, output_tokens: int) -> CostEstimate | None:
    pricing = rates.get(model_id)
    if pricing is None:
        return None
    return CostEstimate(
        model_id=model_id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        input_cost=round(input_tokens * pricing.input_per_mtok / 1_000_000, 6),
        output_cost=round(output_tokens * pricing.output_per_mtok / 1_000_000, 6),
    )
