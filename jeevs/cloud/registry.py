"""Cloud provider registry — validated composition into the plugin runtime.

The plugin runtime's provider vocabulary is the frozen
:data:`PROVIDER_INTERFACES` table (twenty names, each a protocol). This
registry is where a deployment assembles its actual backends:

- A provider registered under an interface name (``github``, ``supabase``,
  ``aws``, …) is validated *structurally* against that protocol — every
  declared method must exist on the implementation, the same check the
  plugin runtime applies to capability bundles. No fake providers pass.
- The six Phase 4 deployment platforms (``cloudflare``, ``railway``,
  ``render``, ``vercel``, ``netlify``, ``neon``) extend the vocabulary;
  their contracts live in :mod:`jeevs.cloud.platforms`.
- ``available=False`` registers a provider honestly as present-but-unusable
  (no credentials, CLI not installed) — the same availability discipline
  as plugin registrations, so dashboards report gaps instead of hiding
  them.

Capability bundles hosted by the :class:`jeevs.plugins.PluginRuntime` take
these providers by constructor injection; nothing here creates a second
dispatch path.
"""

from __future__ import annotations

from jeevs.plugins import PROVIDER_INTERFACES

PLATFORM_PROVIDERS: dict[str, str] = {
    "cloudflare": "DNS/CDN zone management and cache purge (API v4)",
    "railway": "GraphQL control plane for Railway deployments",
    "render": "service listing and deploy triggers (REST v1)",
    "vercel": "project and deployment inspection",
    "netlify": "site listing and build triggers (REST v1)",
    "neon": "serverless Postgres projects and database branches",
}


class CloudRegistrationError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        joined = "\n  - ".join(problems)
        super().__init__(f"cloud provider registration failed:\n  - {joined}")


def _declared_methods(interface: type) -> set[str]:
    return {name for name in dir(interface) if not name.startswith("_")}


class CloudProviderRegistry:
    def __init__(self) -> None:
        self._implementations: dict[str, object] = {}
        self._available: dict[str, bool] = {}

    def register(self, name: str, implementation: object, *,
                 available: bool = True) -> None:
        problems: list[str] = []
        if name in self._implementations:
            problems.append(f"provider {name!r} already registered")
        interface = PROVIDER_INTERFACES.get(name)
        if interface is not None:
            for method in sorted(_declared_methods(interface)):
                if not hasattr(implementation, method):
                    problems.append(
                        f"{name}: implementation lacks {method!r} declared by "
                        f"{interface.__name__}"
                    )
        elif name not in PLATFORM_PROVIDERS:
            known = sorted([*PROVIDER_INTERFACES, *PLATFORM_PROVIDERS])
            problems.append(
                f"unknown provider name {name!r}; known names: {', '.join(known)}"
            )
        if problems:
            raise CloudRegistrationError(problems)
        self._implementations[name] = implementation
        self._available[name] = available

    def get(self, name: str) -> object:
        implementation = self._implementations.get(name)
        if implementation is None:
            raise KeyError(f"no cloud provider registered as {name!r}")
        if not self._available[name]:
            raise KeyError(f"cloud provider {name!r} is registered but unavailable")
        return implementation

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._implementations))

    def describe(self) -> dict[str, dict[str, object]]:
        """JSON-safe inventory for dashboards and the control plane."""
        return {
            name: {
                "available": self._available[name],
                "implementation": type(self._implementations[name]).__name__,
                "contract": (
                    PROVIDER_INTERFACES[name].__name__
                    if name in PROVIDER_INTERFACES
                    else f"platform: {PLATFORM_PROVIDERS.get(name, 'custom')}"
                ),
            }
            for name in self.names()
        }
