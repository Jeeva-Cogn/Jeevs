"""Assembly — bundles into the runtime, the organization onto Prime.

Two composition steps every deployment performs, written once:

- :func:`register_bundles` hosts the fifteen capability bundles in the
  plugin runtime (versioned registrations, ``provides`` derived from the
  frozen capability interfaces — never hand-listed).
- :func:`bind_governed_organization` binds all 35 specialists to Prime
  with **per-specialist governed kits** from ``runtime.kit_for``: every
  capability call a specialist makes carries its identity as the
  governance actor through the fail-closed ``PRE_TOOL_USE`` chain and
  lands in plugin health. This uses only public Phase 2.5/3B/3C seams —
  ``validate_assembly`` for whole-assembly validation, ``PROCEDURES`` and
  ``SpecialistExecutor`` for construction, ``ImplementationRegistry`` for
  the binding — with the same validation guarantees as
  ``build_implementations`` plus governance attribution.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from jeevs.agents import (
    CAPABILITY_INTERFACES,
    PROCEDURES,
    CapabilityKit,
    CognitionProvider,
    SpecialistExecutor,
    validate_assembly,
)
from jeevs.organization import ImplementationRegistry, OrganizationRegistry, bind_to_prime
from jeevs.platform.bundles import (
    AiBundle,
    AndroidBundle,
    CiBundle,
    DockerBundle,
    DocsBundle,
    FastapiBundle,
    FlutterBundle,
    GitBundle,
    LoadTestBundle,
    ObservabilityBundle,
    PostgresBundle,
    PythonBundle,
    ReleaseBundle,
    SecurityBundle,
    WebBundle,
)
from jeevs.plugins import (
    DockerCli,
    LocalArtifactStore,
    LocalGit,
    LocalTerminal,
    PluginRegistration,
    PluginRuntime,
    PythonToolchain,
    WorkspaceFilesystem,
)
from jeevs.prime import Prime

BUNDLE_VERSION = "4.0.0"


def standard_bundles(
    workspace: Path,
    *,
    cognition: CognitionProvider | None = None,
    service_base_url: str = "",
    postgres_dsn: str = "",
    accessibility_command: tuple[str, ...] = (),
    load_command: tuple[str, ...] = (),
    probe_client: httpx.AsyncClient | None = None,
) -> dict[str, object]:
    """The fifteen bundles over the real local providers, keyed by plugin id.

    Optional backends (running service URL, Postgres DSN, accessibility and
    load tools, a model provider for evals) arrive by configuration; a
    bundle whose backend is absent fails each call honestly at call time.
    """
    workspace = Path(workspace)
    fs = WorkspaceFilesystem(workspace)
    terminal = LocalTerminal(workspace)
    git = LocalGit(terminal)
    python = PythonToolchain(terminal)
    docker = DockerCli(terminal)
    return {
        "git-tools": GitBundle(fs, git),
        "python-tools": PythonBundle(python),
        "fastapi-tools": FastapiBundle(service_base_url=service_base_url,
                                       client=probe_client),
        "postgres-tools": PostgresBundle(terminal, dsn=postgres_dsn),
        "flutter-tools": FlutterBundle(terminal),
        "android-tools": AndroidBundle(terminal, workspace),
        "web-tools": WebBundle(terminal,
                               accessibility_command=accessibility_command),
        "docker-tools": DockerBundle(docker),
        "ci-tools": CiBundle(),
        "release-tools": ReleaseBundle(terminal, workspace),
        "observability-tools": ObservabilityBundle(terminal),
        "security-tools": SecurityBundle(terminal, workspace),
        "ai-tools": AiBundle(fs, cognition),
        "load-test-tools": LoadTestBundle(terminal, load_command=load_command),
        "docs-tools": DocsBundle(terminal, workspace),
    }


def _declared_methods(interface: type) -> tuple[str, ...]:
    return tuple(sorted(
        name for name in dir(interface) if not name.startswith("_")
    ))


def register_bundles(runtime: PluginRuntime,
                     bundles: dict[str, object]) -> None:
    """Host every bundle in the runtime; ``provides`` comes from the frozen

    interface, so an incomplete bundle fails registration, not a directive."""
    for plugin_id in sorted(bundles):
        interface = CAPABILITY_INTERFACES[plugin_id]
        runtime.register(PluginRegistration(
            plugin_id=plugin_id,
            version=BUNDLE_VERSION,
            implementation=bundles[plugin_id],
            provides=_declared_methods(interface),
        ))


def bind_governed_organization(
    prime: Prime,
    org: OrganizationRegistry,
    library,
    runtime: PluginRuntime,
    cognition: CognitionProvider,
) -> ImplementationRegistry:
    """Bind all specialists to Prime, each with its governed runtime kit."""
    # Whole-assembly validation first (procedures ↔ specialists, skill
    # compositions, capability coverage) against the runtime's registrations.
    presence = CapabilityKit({
        registration.plugin_id: registration.implementation
        for registration in runtime.plugins()
    })
    compositions = validate_assembly(org, library, presence)

    registry = ImplementationRegistry()
    for spec in org.specialists():
        composition = compositions[spec.specialist_id]
        procedure_cls = PROCEDURES[spec.specialist_id]
        kit = runtime.kit_for(spec.specialist_id)

        def factory(spec=spec, composition=composition,
                    procedure_cls=procedure_cls, kit=kit):
            return SpecialistExecutor(
                spec=spec,
                composition=composition,
                kit=kit,
                cognition=cognition,
                procedure=procedure_cls(),
            )

        registry.register(spec.specialist_id, lambda _spec, f=factory: f())
    bind_to_prime(prime, org, registry)
    return registry


def make_artifact_store(state_dir: Path) -> LocalArtifactStore:
    return LocalArtifactStore(Path(state_dir) / "artifacts")
