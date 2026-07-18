"""Release engineering — versioning, SBOM, changelog, and signed builds.

Everything here is verifiable, not asserted:

- :mod:`.versioning` — SemVer with pre-release tags and bump operations.
- :mod:`.sbom` — a real CycloneDX SBOM from the installed environment
  (inventory, not a vulnerability report).
- :mod:`.build` — reproducible build manifests (sorted per-file SHA-256 + a
  deterministic aggregate hash) that can be Ed25519-signed and verified.
- :mod:`.changelog` — structured changelog and per-version release notes.

    python -m jeevs.release -o release/
"""

from jeevs.release.build import (
    BuildManifest,
    build_manifest,
    sign_manifest,
    verify_manifest,
)
from jeevs.release.changelog import Changelog, ReleaseEntry
from jeevs.release.sbom import component_count, generate_sbom, sbom_json
from jeevs.release.versioning import (
    Version,
    VersionError,
    current_version,
    precedes,
)

__all__ = [
    "BuildManifest",
    "Changelog",
    "ReleaseEntry",
    "Version",
    "VersionError",
    "build_manifest",
    "component_count",
    "current_version",
    "generate_sbom",
    "precedes",
    "sbom_json",
    "sign_manifest",
    "verify_manifest",
]
