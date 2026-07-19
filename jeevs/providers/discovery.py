"""Automatic provider discovery, routing, and failover.

:func:`discover` reads the environment (an injectable mapping — tests are
hermetic), initializes **only the providers whose keys are present**, and
returns a :class:`ProviderDirectory`:

- every configured provider is registered on one
  :class:`~jeevs.providers.service.ProviderService` (the frozen routing/
  retry/fallback/health layer, reused unchanged);
- :meth:`ProviderDirectory.fallback_chain` is the automatic cross-provider
  failover order: the preferred provider's model first, then every other
  configured provider's model — a call that exhausts one vendor moves to
  the next, and the session never dies with a healthy vendor remaining;
- :meth:`health_check` and :meth:`benchmark` perform **real** minimal
  completions on demand (never at import) and report exactly what
  happened;
- with nothing configured the directory is empty, nothing crashes, and
  :meth:`ProviderDirectory.guidance` / :class:`AutoCognition` present the
  supported-provider message instead of failing mysteriously.

Priority when choosing the active provider:

1. the operator's preference (``JEEVS_PROVIDER`` or :meth:`switch`),
2. configured providers in catalog order,
3. optionally re-ordered by policy — ``latency`` (observed health
   latency, measured entries first) or ``cost`` (configured pricing;
   providers without known rates keep their order and say so).
"""

from __future__ import annotations

import os
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from jeevs.agents import CognitionError, CognitionRequest, CognitionResponse
from jeevs.providers.base import (
    ModelCapabilities,
    ModelMessage,
    ModelProvider,
    ModelRequest,
)
from jeevs.providers.catalog import (
    CATALOG_BY_ID,
    PROVIDER_CATALOG,
    ProviderSpec,
    missing_provider_guidance,
    override_env_names,
)
from jeevs.providers.cognition import ModelCognitionProvider
from jeevs.providers.service import ProviderService


@dataclass(frozen=True, slots=True)
class ConfiguredProvider:
    """One provider that discovery actually initialized."""

    spec: ProviderSpec
    provider: ModelProvider
    model: str                       # active model (default or override)
    base_url: str
    note: str = ""


@dataclass(frozen=True, slots=True)
class HealthProbe:
    """One real health/benchmark observation — what actually happened."""

    provider_id: str
    model: str
    ok: bool
    latency_ms: float
    detail: str = ""


class ProviderDirectory:
    """The discovered providers and the automatic routing over them."""

    def __init__(self, entries: tuple[ConfiguredProvider, ...],
                 service: ProviderService,
                 skipped: tuple[tuple[str, str], ...] = (),
                 preferred: str = "") -> None:
        self.entries = entries
        self.service = service
        self.skipped = skipped            # (provider_id, reason) not initialized
        self._preferred = preferred
        self._policy = "auto"
        self._probes: dict[str, HealthProbe] = {}

    # -- introspection --------------------------------------------------------

    @property
    def configured(self) -> bool:
        return bool(self.entries)

    def get(self, provider_id: str) -> ConfiguredProvider:
        for entry in self.entries:
            if entry.spec.provider_id == provider_id:
                return entry
        raise KeyError(
            f"provider {provider_id!r} is not configured; configured: "
            + (", ".join(e.spec.provider_id for e in self.entries) or "none")
        )

    def guidance(self) -> str:
        return missing_provider_guidance()

    def describe(self) -> tuple[dict[str, Any], ...]:
        """Configuration + health for display. API keys never appear."""
        rows = []
        for entry in self.ordered():
            probe = self._probes.get(entry.spec.provider_id)
            rows.append({
                "provider": entry.spec.provider_id,
                "display_name": entry.spec.display_name,
                "model": entry.model,
                "base_url": entry.base_url or "(sdk default)",
                "current": entry.spec.provider_id == self.current_id(),
                "health": (
                    {"ok": probe.ok, "latency_ms": round(probe.latency_ms, 1),
                     "detail": probe.detail}
                    if probe else "unprobed"
                ),
                "note": entry.note,
            })
        return tuple(rows)

    # -- priority and policy --------------------------------------------------

    def current_id(self) -> str | None:
        ordered = self.ordered()
        return ordered[0].spec.provider_id if ordered else None

    def switch(self, provider_id: str) -> ConfiguredProvider:
        """Prefer one configured provider for this process (runtime state;
        set JEEVS_PROVIDER to persist the choice across restarts)."""
        entry = self.get(provider_id)
        self._preferred = provider_id
        return entry

    def auto(self) -> None:
        """Return to automatic ordering (drop the runtime preference)."""
        self._preferred = ""
        self._policy = "auto"

    def set_policy(self, policy: str) -> None:
        if policy not in ("auto", "latency", "cost"):
            raise ValueError("policy must be auto, latency, or cost")
        self._policy = policy

    def ordered(self) -> tuple[ConfiguredProvider, ...]:
        entries = list(self.entries)
        if self._policy == "latency":
            # Measured (and healthy) first, by observed latency; unmeasured
            # keep catalog order after them — never invent a latency.
            def latency_key(entry: ConfiguredProvider) -> tuple[int, float]:
                probe = self._probes.get(entry.spec.provider_id)
                if probe is None or not probe.ok:
                    return (1, 0.0)
                return (0, probe.latency_ms)
            entries.sort(key=latency_key)
        elif self._policy == "cost":
            def cost_key(entry: ConfiguredProvider) -> tuple[int, float]:
                estimate = self.service.estimate_cost(entry.model, 1000, 1000)
                if estimate is None:
                    return (1, 0.0)   # unknown rates keep relative order
                return (0, estimate.total)
            entries.sort(key=cost_key)
        if self._preferred:
            entries.sort(
                key=lambda e: 0 if e.spec.provider_id == self._preferred else 1
            )
        return tuple(entries)

    # -- failover -------------------------------------------------------------

    def fallback_chain(self) -> tuple[str, ...]:
        """Model ids across configured providers, in priority order — the
        automatic cross-provider failover chain."""
        return tuple(entry.model for entry in self.ordered())

    # -- real probes (on demand, never at import) -----------------------------

    async def health_check(self, provider_id: str | None = None,
                           *, max_output_tokens: int = 8
                           ) -> tuple[HealthProbe, ...]:
        """A real one-token completion against each (or one) provider."""
        targets = (
            [self.get(provider_id)] if provider_id else list(self.entries)
        )
        probes: list[HealthProbe] = []
        for entry in targets:
            request = ModelRequest(
                model=entry.model,
                messages=(ModelMessage("user", "Reply with the word: ok"),),
                max_output_tokens=max_output_tokens,
            )
            started = time.monotonic()
            try:
                response = await self.service.complete(request)
                probe = HealthProbe(
                    provider_id=entry.spec.provider_id,
                    model=response.model, ok=True,
                    latency_ms=(time.monotonic() - started) * 1000,
                    detail=f"answered via {response.provider or 'provider'}",
                )
            except Exception as exc:
                probe = HealthProbe(
                    provider_id=entry.spec.provider_id,
                    model=entry.model, ok=False,
                    latency_ms=(time.monotonic() - started) * 1000,
                    detail=f"{type(exc).__name__}: {exc}",
                )
            self._probes[entry.spec.provider_id] = probe
            probes.append(probe)
        return tuple(probes)

    async def benchmark(self, *, rounds: int = 1) -> tuple[HealthProbe, ...]:
        """Timed real completions per provider (``rounds`` each; the probe
        keeps the best observed latency). Failures are reported, not
        hidden."""
        results: list[HealthProbe] = []
        for entry in self.entries:
            best: HealthProbe | None = None
            for _ in range(max(1, rounds)):
                probes = await self.health_check(entry.spec.provider_id)
                probe = probes[0]
                if best is None or (probe.ok and probe.latency_ms <
                                    best.latency_ms) or (probe.ok and not best.ok):
                    best = probe
            assert best is not None
            results.append(best)
        return tuple(results)


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def _build_provider(spec: ProviderSpec, api_key: str, base_url: str,
                    model: str, client: Any) -> tuple[ModelProvider, str]:
    """Construct the adapter for one spec; returns (provider, note)."""
    capabilities: dict[str, ModelCapabilities] = {
        rec.model_id: rec.capabilities() for rec in spec.models
    }
    note = ""
    if model not in capabilities:
        # An override names a model outside the catalog: serve it with a
        # conservative declared window and say so.
        capabilities[model] = ModelCapabilities(
            model_id=model, context_window=128_000, max_output_tokens=8_192,
            display_name=model,
        )
        note = (f"model {model!r} is an override outside the catalog; "
                "conservative 128k/8k limits applied")

    if spec.protocol == "anthropic":
        from jeevs.providers.anthropic_provider import AnthropicProvider
        return AnthropicProvider(api_key=api_key), note
    if spec.protocol == "gemini":
        from jeevs.providers.gemini_provider import GeminiProvider
        return GeminiProvider(
            api_key=api_key,
            base_url=base_url or spec.base_url,
            client=client,
        ), note
    from jeevs.providers.openai_compatible import OpenAICompatibleProvider
    return OpenAICompatibleProvider(
        name=spec.provider_id,
        base_url=base_url or spec.base_url,
        api_key=api_key,
        client=client,
        model_capabilities=capabilities,
        max_tokens_field=spec.max_tokens_field,
    ), note


def discover(env: Mapping[str, str] | None = None, *,
             service: ProviderService | None = None,
             client_factory: Any = None) -> ProviderDirectory:
    """Detect configured providers and build the directory.

    ``env`` defaults to ``os.environ``; ``client_factory(spec)`` lets tests
    inject hermetic transports per provider. Providers whose adapters
    cannot be constructed (e.g. the Anthropic SDK not installed) are
    skipped **with the reason recorded** — discovery never crashes and
    never pretends."""
    env = os.environ if env is None else env
    service = service or ProviderService()
    entries: list[ConfiguredProvider] = []
    skipped: list[tuple[str, str]] = []

    for spec in PROVIDER_CATALOG:
        api_key = env.get(spec.env_var, "").strip()
        if not api_key:
            continue
        base_var, model_var = override_env_names(spec)
        base_url = env.get(base_var, "").strip() or spec.base_url
        model = env.get(model_var, "").strip() or spec.default_model
        client = client_factory(spec) if client_factory else None
        try:
            provider, note = _build_provider(spec, api_key, base_url,
                                             model, client)
        except Exception as exc:
            skipped.append((spec.provider_id,
                            f"{type(exc).__name__}: {exc}"))
            continue
        models = {rec.model_id for rec in spec.models} | {model}
        try:
            service.register(provider, models=sorted(models),
                             prefixes=spec.prefixes)
        except ValueError as exc:
            skipped.append((spec.provider_id, str(exc)))
            continue
        entries.append(ConfiguredProvider(
            spec=spec, provider=provider, model=model,
            base_url=base_url, note=note,
        ))

    preferred = env.get("JEEVS_PROVIDER", "").strip()
    if preferred and preferred not in CATALOG_BY_ID:
        skipped.append((preferred, "JEEVS_PROVIDER names an unknown provider"))
        preferred = ""
    if preferred and all(e.spec.provider_id != preferred for e in entries):
        skipped.append((preferred,
                        "JEEVS_PROVIDER names a provider with no key set"))
        preferred = ""
    return ProviderDirectory(
        entries=tuple(entries), service=service,
        skipped=tuple(skipped), preferred=preferred,
    )


# ---------------------------------------------------------------------------
# The cognition seam, automatically routed with failover
# ---------------------------------------------------------------------------

class AutoCognition:
    """A :class:`jeevs.agents.CognitionProvider` over the directory.

    Every call routes to the current priority order and fails over across
    providers per call, so a session survives a provider dying mid-way —
    the next call simply lands on the next configured vendor. With nothing
    configured it raises a :class:`CognitionError` carrying the full
    supported-provider guidance instead of a cryptic failure."""

    def __init__(self, directory: ProviderDirectory) -> None:
        self._directory = directory

    async def generate(self, request: CognitionRequest) -> CognitionResponse:
        chain = self._directory.fallback_chain()
        if not chain:
            raise CognitionError(self._directory.guidance())
        delegate = ModelCognitionProvider(
            self._directory.service, model=chain[0],
            fallback_models=chain[1:],
        )
        return await delegate.generate(request)
