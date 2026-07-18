"""Plugins: validate a plugin manifest against the closed capability set.

    python -m examples.plugin_manifest
"""

from __future__ import annotations

from typing import Any


def main() -> dict[str, Any]:
    from jeevs.plugins.system import PluginManifest

    manifest = PluginManifest(
        id="acme-metrics",
        name="Acme Metrics Exporter",
        version="1.2.0",
        description="Exports custom engineering metrics.",
        entry_point="acme_metrics.plugin",
        capabilities=["metrics", "events"],
        requires_jeevs="0.1",
    )

    # An undeclared manifest key is rejected (extra="forbid").
    rejected_unknown = False
    try:
        PluginManifest(
            id="bad", name="Bad", version="1.0.0", description="x",
            entry_point="x.y", capabilities=["metrics"],
            secret_backdoor=True)  # type: ignore[call-arg]
    except Exception:  # noqa: BLE001
        rejected_unknown = True

    result = {
        "id": manifest.id,
        "capabilities": list(manifest.capabilities),
        "requires_jeevs": manifest.requires_jeevs,
        "rejects_unknown_keys": rejected_unknown,
    }
    print(f"valid manifest {manifest.id} caps={result['capabilities']}; "
          f"unknown keys rejected={rejected_unknown}")
    return result


if __name__ == "__main__":
    main()
