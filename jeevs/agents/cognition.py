"""The cognition seam — model-backed generation behind one protocol.

Specialists whose work is generative (designs, code, analyses, documents)
produce it through :class:`CognitionProvider`, injected at construction —
the same seam discipline as Prime's Advisor. The provider is model-backed
in production (a plugin-runtime capability once a provider client exists)
and scripted in tests; specialist behavior code is identical either way.

Budget honesty lives here: every response carries actual token usage, and
the executor meters calls against the specialist's reasoning allowance —
a specialist cannot think past its budget.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class CognitionRequest:
    """One generation request.

    ``method`` is the specialist's skill-derived instructions (its *how*);
    ``work_order`` is the step's task; ``inputs`` are the structured
    materials (dependency outputs, provided data). The specialist never
    sends conversation history — only its assembled working set.
    """

    purpose: str                       # e.g. "design-api-contract"
    method: str                        # skill composition digest
    work_order: str                    # the step description (task)
    inputs: dict[str, Any] = field(default_factory=dict)
    max_output_tokens: int = 8_000


@dataclass(frozen=True, slots=True)
class CognitionResponse:
    content: str                       # the produced artifact body
    input_tokens: int
    output_tokens: int
    notes: str = ""                    # provider-side remarks (model id, etc.)


class CognitionError(RuntimeError):
    """The provider could not produce usable output (after its own bounded

    retry policy); the specialist fails the attempt honestly."""


class CognitionProvider(Protocol):
    async def generate(self, request: CognitionRequest) -> CognitionResponse: ...
