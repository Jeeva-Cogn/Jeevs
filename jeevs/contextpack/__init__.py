"""Repository context packing — the Repomix idea on Jeevs's architecture.

Packs a repository into a single token-budgeted, LLM-ready bundle with a
directory tree and a Python code map (imports + top-level symbols — the
Graphify idea). It composes the frozen token engine's budget model and the
existing hashing; it skips caches/binaries/oversized files and redacts obvious
secrets. Token counts are honest approximations, never exact-BPE claims.

    python -m jeevs.contextpack . -o bundle.md --budget 50000
"""

from jeevs.contextpack.packer import (
    ModuleMap,
    PackedFile,
    PackOptions,
    RepositoryBundle,
    SkippedFile,
    estimate_tokens,
    pack_repository,
)

__all__ = [
    "ModuleMap",
    "PackOptions",
    "PackedFile",
    "RepositoryBundle",
    "SkippedFile",
    "estimate_tokens",
    "pack_repository",
]
