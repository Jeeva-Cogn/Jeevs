"""Model-backed cognition — the frozen seams, finally fed by real models.

Two adapters, one service:

- :class:`ModelCognitionProvider` implements the Phase 3B specialist seam
  (:class:`jeevs.agents.CognitionProvider`): a specialist's method, work
  order, and structured inputs become one provider-neutral request; the
  response's *actual* token usage flows back so the executor's budget
  metering stays honest.
- :class:`ModelGenerationBackend` implements the Phase 3C plugin-runtime
  contract (:class:`jeevs.plugins.ClaudeCodeProvider`): the same delegation
  as a governed capability call, returning a :class:`ProviderResult` whose
  failures are results, not exceptions, so plugin health sees them.

Neither adapter modifies the frozen packages — they satisfy protocols.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from jeevs.agents import CognitionError, CognitionRequest, CognitionResponse
from jeevs.plugins import ProviderResult
from jeevs.providers.base import DEFAULT_MODEL, ModelMessage, ModelRequest
from jeevs.providers.service import AllModelsFailedError, NoProviderError, ProviderService


def _prompt(work_order: str, inputs: Mapping[str, Any]) -> str:
    sections = [f"## Work order\n\n{work_order}"]
    if inputs:
        rendered = json.dumps(inputs, indent=2, default=str, sort_keys=True)
        sections.append(f"## Inputs\n\n```json\n{rendered}\n```")
    sections.append(
        "## Delivery\n\nProduce the artifact the work order asks for — "
        "complete and directly usable, no placeholders, no commentary "
        "about the task itself."
    )
    return "\n\n".join(sections)


def _system(purpose: str, method: str) -> str:
    return (
        f"You are a specialist executor inside Jeevs Software performing: "
        f"{purpose}.\n\nFollow this method exactly — it is your skill "
        f"composition, distilled from the organization's standards:\n\n{method}"
    )


class ModelCognitionProvider:
    """The specialist cognition seam, served by the provider service."""

    def __init__(self, service: ProviderService, *, model: str = DEFAULT_MODEL,
                 fallback_models: tuple[str, ...] = ()) -> None:
        self._service = service
        self._model = model
        self._fallbacks = fallback_models

    async def generate(self, request: CognitionRequest) -> CognitionResponse:
        model_request = ModelRequest(
            model=self._model,
            system=_system(request.purpose, request.method),
            messages=(ModelMessage("user", _prompt(request.work_order,
                                                   request.inputs)),),
            max_output_tokens=request.max_output_tokens,
        )
        try:
            response = await self._service.complete(
                model_request, fallback_models=self._fallbacks,
            )
        except (AllModelsFailedError, NoProviderError) as exc:
            raise CognitionError(str(exc)) from exc
        if not response.content.strip():
            raise CognitionError(
                f"model {response.model} returned empty content "
                f"(stop_reason={response.stop_reason!r})"
            )
        return CognitionResponse(
            content=response.content,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            notes=f"provider={response.provider} model={response.model}",
        )


class ModelGenerationBackend:
    """The plugin runtime's ``claude-code`` provider contract, model-backed."""

    def __init__(self, service: ProviderService, *, model: str = DEFAULT_MODEL,
                 fallback_models: tuple[str, ...] = ()) -> None:
        self._service = service
        self._model = model
        self._fallbacks = fallback_models

    async def generate(self, purpose: str, instructions: str,
                       payload: Mapping[str, Any],
                       max_output_tokens: int) -> ProviderResult:
        request = ModelRequest(
            model=self._model,
            system=_system(purpose, instructions),
            messages=(ModelMessage("user", _prompt(purpose, dict(payload))),),
            max_output_tokens=max_output_tokens,
        )
        try:
            response = await self._service.complete(
                request, fallback_models=self._fallbacks,
            )
        except (AllModelsFailedError, NoProviderError) as exc:
            return ProviderResult(
                ok=False,
                action=f"generate:{purpose}",
                summary=f"{type(exc).__name__}: {exc}",
            )
        return ProviderResult(
            ok=True,
            action=f"generate:{purpose}",
            summary=(f"model={response.model} input_tokens={response.input_tokens} "
                     f"output_tokens={response.output_tokens}"),
            output=response.content,
            data={
                "model": response.model,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "stop_reason": response.stop_reason,
            },
        )
