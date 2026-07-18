"""Software Bill of Materials — a real inventory of installed dependencies.

The SBOM is generated from :mod:`importlib.metadata`, so it reflects what is
actually installed in the running environment — not a hand-maintained list
that can drift. The output is CycloneDX-flavoured JSON (a widely consumed
SBOM format). It is an *inventory*, not a vulnerability report: it records
components and versions truthfully and makes no security claims about them.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from importlib.metadata import distributions
from typing import Any

from jeevs import __version__


def _components() -> list[dict[str, Any]]:
    seen: dict[str, str] = {}
    for dist in distributions():
        name = dist.metadata["Name"]
        if name and name not in seen:
            seen[name] = dist.version or "0"
    return [
        {"type": "library", "name": name, "version": version,
         "purl": f"pkg:pypi/{name}@{version}"}
        for name, version in sorted(seen.items())
    ]


def generate_sbom() -> dict[str, Any]:
    """A CycloneDX-style SBOM of the installed environment."""
    components = _components()
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(UTC).isoformat(),
            "component": {
                "type": "application",
                "name": "jeevs",
                "version": __version__,
            },
        },
        "components": components,
    }


def sbom_json(*, indent: int = 2) -> str:
    return json.dumps(generate_sbom(), indent=indent, sort_keys=True)


def component_count() -> int:
    return len(_components())
