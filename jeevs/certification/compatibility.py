"""Backward-compatibility and configuration certification.

The public API surface is the promise Jeevs makes to everyone who builds on
it. :func:`public_surface` snapshots every public symbol exported by the
package's public modules; the compatibility check compares the live surface
against a committed baseline and fails on any *removal* (additions are fine —
they do not break callers). The remaining checks prove the configuration,
plugin, and provider systems load and validate on a clean, keyless install.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

from jeevs.certification.reports import CertificationReport, CheckResult, _f, _p, _w

_BASELINE_PATH = Path(__file__).resolve().parent / "api_baseline.json"

# The public modules whose ``__all__`` forms the compatibility surface. These
# are the import paths third parties are expected to use.
PUBLIC_MODULES: tuple[str, ...] = (
    "jeevs",
    "jeevs.persistence",
    "jeevs.providers",
    "jeevs.memory",
    "jeevs.events",
    "jeevs.workflow",
    "jeevs.routing",
    "jeevs.plugins",
    "jeevs.autonomy",
    "jeevs.distributed",
    "jeevs.security",
    "jeevs.artifacts",
    "jeevs.api",
    "jeevs.sdk",
)


def public_surface() -> dict[str, list[str]]:
    """Map each public module to its exported public names (sorted)."""
    surface: dict[str, list[str]] = {}
    for name in PUBLIC_MODULES:
        module = importlib.import_module(name)
        exported = getattr(module, "__all__", None)
        if exported is None:
            exported = [n for n in vars(module) if not n.startswith("_")]
        surface[name] = sorted(set(exported))
    return surface


def load_baseline() -> dict[str, list[str]]:
    if not _BASELINE_PATH.exists():
        return {}
    data: dict[str, list[str]] = json.loads(
        _BASELINE_PATH.read_text(encoding="utf-8"))
    return data


def write_baseline(surface: dict[str, list[str]] | None = None) -> Path:
    """Persist the current surface as the compatibility baseline."""
    data = surface or public_surface()
    _BASELINE_PATH.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return _BASELINE_PATH


def check_api_compatibility() -> CheckResult:
    baseline = load_baseline()
    if not baseline:
        return _w("api-compatibility",
                  "no API baseline recorded; nothing to compare against")
    current = public_surface()
    removed: dict[str, list[str]] = {}
    for module, names in baseline.items():
        live = set(current.get(module, []))
        gone = sorted(set(names) - live)
        if gone:
            removed[module] = gone
    if removed:
        return _f("api-compatibility",
                  "public symbols removed since the baseline (breaking)",
                  removed=removed)
    added = {m: sorted(set(current.get(m, [])) - set(baseline.get(m, [])))
             for m in current}
    added = {m: v for m, v in added.items() if v}
    return _p("api-compatibility",
              "no public symbol removed since the baseline",
              modules=len(baseline), added=added)


def check_config_validation() -> CheckResult:
    from jeevs.config import load_config

    try:
        config = load_config()
    except Exception as exc:  # noqa: BLE001
        return _f("config-validation", f"load_config() raised: {exc}")
    # A second load must produce an equivalent, deterministic config.
    again = load_config()
    if config.model_dump() != again.model_dump():
        return _f("config-validation", "load_config() is not deterministic")
    return _p("config-validation",
              "default configuration loads and validates deterministically")


def check_plugin_compatibility() -> CheckResult:
    """The capability vocabulary is closed and the manifest schema rejects
    unknown keys — a plugin cannot smuggle undeclared intent."""
    from typing import get_args

    from jeevs.plugins.system import Capability, PluginManifest

    capabilities = get_args(Capability)
    if not capabilities:
        return _f("plugin-compatibility", "capability vocabulary is empty")
    manifest = PluginManifest(
        id="sample-plugin", name="Sample", version="1.0.0",
        description="A structurally valid sample manifest.",
        entry_point="sample_plugin.main", capabilities=["metrics"])
    if manifest.requires_jeevs.count(".") != 1:
        return _f("plugin-compatibility",
                  "requires_jeevs is not major.minor shaped")
    try:
        PluginManifest(
            id="bad", name="Bad", version="1.0.0", description="x",
            entry_point="x.y", capabilities=["metrics"],
            undeclared_field="smuggled")  # type: ignore[call-arg]
    except Exception:
        rejects_unknown = True
    else:
        rejects_unknown = False
    if not rejects_unknown:
        return _f("plugin-compatibility",
                  "manifest schema accepted an undeclared field")
    return _p("plugin-compatibility",
              f"{len(capabilities)} closed capabilities; manifest rejects "
              "unknown keys", capabilities=list(capabilities))


def check_provider_compatibility() -> CheckResult:
    """Provider routing resolves registered ids and fails closed on unknown
    ones — verified with a stub provider, no network or API key."""
    from jeevs.providers import NoProviderError, ProviderService

    class _Stub:
        name = "stub"

        async def generate(self, request: Any) -> Any:  # pragma: no cover
            raise NotImplementedError

    service = ProviderService()
    service.register(_Stub(), models=["stub-model"])  # type: ignore[arg-type]
    resolved = service.provider_for("stub-model")
    if resolved.name != "stub":
        return _f("provider-compatibility", "exact model id did not resolve")
    try:
        service.provider_for("no-such-model")
    except NoProviderError:
        fails_closed = True
    else:
        fails_closed = False
    if not fails_closed:
        return _f("provider-compatibility",
                  "unknown model id did not fail closed")
    return _p("provider-compatibility",
              "provider routing resolves ids and fails closed on unknowns")


def certify_compatibility() -> CertificationReport:
    return CertificationReport.of("compatibility", [
        check_api_compatibility(),
        check_config_validation(),
        check_plugin_compatibility(),
        check_provider_compatibility(),
    ])
