"""Artifact management — versioned, content-addressed, signed, tracked.

Artifacts are the durable outputs of engineering work — built binaries,
generated documents, datasets, reports. This package versions them, hashes
their content (deduplicated by address), records provenance (who produced
what from which inputs), signs them (Ed25519), tracks a lifecycle, and
maintains the dependency graph between them — over the frozen persistence
layer and the shared crypto primitives.
"""

from jeevs.artifacts.registry import (
    Artifact,
    ArtifactError,
    ArtifactRegistry,
    Lifecycle,
    Provenance,
)
from jeevs.artifacts.store import (
    ArtifactBlobStore,
    FileArtifactBlobStore,
    KvArtifactBlobStore,
)

__all__ = [
    "Artifact",
    "ArtifactBlobStore",
    "ArtifactError",
    "ArtifactRegistry",
    "FileArtifactBlobStore",
    "KvArtifactBlobStore",
    "Lifecycle",
    "Provenance",
]
