"""Artifact system: hashing, versioning, provenance, signatures, lifecycle,

storage abstraction, and dependency tracking."""

import pytest

from jeevs.artifacts import (
    ArtifactError,
    ArtifactRegistry,
    FileArtifactBlobStore,
    KvArtifactBlobStore,
    Lifecycle,
)
from jeevs.persistence import InMemoryKeyValueStore, SqliteKeyValueStore
from jeevs.security.crypto import generate_ed25519_keypair, sha256_hex


@pytest.fixture
def registry(tmp_path):
    kv = SqliteKeyValueStore(tmp_path / "kv.db")
    return ArtifactRegistry(kv, KvArtifactBlobStore(kv))


# -- hashing / storage ----------------------------------------------------------

async def test_content_hashing_and_retrieval(registry) -> None:
    artifact = await registry.register("report.pdf", b"PDF-bytes",
                                       producer="docs-specialist")
    assert artifact.content_hash == sha256_hex(b"PDF-bytes")
    assert artifact.size == 9
    assert await registry.content(artifact.artifact_id) == b"PDF-bytes"


async def test_deduplication_by_content(registry) -> None:
    a = await registry.register("a.bin", b"same", producer="p")
    b = await registry.register("b.bin", b"same", producer="p")
    # Identical content → identical hash (stored once).
    assert a.content_hash == b.content_hash


async def test_integrity_verification(registry) -> None:
    artifact = await registry.register("x", b"data", producer="p")
    assert await registry.verify_integrity(artifact.artifact_id) is True


async def test_file_blob_store(tmp_path) -> None:
    kv = InMemoryKeyValueStore()
    registry = ArtifactRegistry(kv, FileArtifactBlobStore(tmp_path / "blobs"))
    artifact = await registry.register("f", b"filedata", producer="p")
    assert await registry.content(artifact.artifact_id) == b"filedata"
    assert await registry.verify_integrity(artifact.artifact_id) is True


# -- versioning -----------------------------------------------------------------

async def test_versioning_auto_increments(registry) -> None:
    v1 = await registry.register("build", b"v1", producer="p")
    v2 = await registry.register("build", b"v2", producer="p")
    assert (v1.version, v2.version) == (1, 2)
    assert [a.version for a in await registry.versions("build")] == [1, 2]
    assert (await registry.latest("build")).version == 2


# -- provenance -----------------------------------------------------------------

async def test_provenance_recorded(registry) -> None:
    source = await registry.register("src", b"source", producer="p")
    built = await registry.register(
        "out", b"output", producer="build-worker",
        inputs=(source.artifact_id,), command="make build",
        depends_on=(source.artifact_id,))
    assert built.provenance.producer == "build-worker"
    assert built.provenance.command == "make build"
    assert built.provenance.inputs == (source.artifact_id,)


# -- signatures -----------------------------------------------------------------

async def test_signing_and_verification(registry) -> None:
    priv, pub = generate_ed25519_keypair()
    artifact = await registry.register("signed", b"payload", producer="p",
                                       sign_with=priv, signer="release-key")
    assert artifact.signature
    assert await registry.verify_signature(artifact.artifact_id, pub) is True
    # A different key does not verify.
    _, other_pub = generate_ed25519_keypair()
    assert await registry.verify_signature(artifact.artifact_id, other_pub) is False


async def test_unsigned_artifact_does_not_verify(registry) -> None:
    _, pub = generate_ed25519_keypair()
    artifact = await registry.register("plain", b"x", producer="p")
    assert await registry.verify_signature(artifact.artifact_id, pub) is False


# -- lifecycle ------------------------------------------------------------------

async def test_lifecycle_transitions(registry) -> None:
    artifact = await registry.register("x", b"data", producer="p")
    assert artifact.lifecycle == Lifecycle.DRAFT
    published = await registry.transition(artifact.artifact_id,
                                          Lifecycle.PUBLISHED)
    assert published.lifecycle == Lifecycle.PUBLISHED
    deprecated = await registry.transition(artifact.artifact_id,
                                           Lifecycle.DEPRECATED)
    assert deprecated.lifecycle == Lifecycle.DEPRECATED


async def test_illegal_lifecycle_transition_rejected(registry) -> None:
    artifact = await registry.register("x", b"data", producer="p")
    # DRAFT -> DEPRECATED is not allowed (must publish first).
    with pytest.raises(ArtifactError, match="illegal lifecycle"):
        await registry.transition(artifact.artifact_id, Lifecycle.DEPRECATED)


# -- dependency tracking --------------------------------------------------------

async def test_dependency_closure_and_dependents(registry) -> None:
    a = await registry.register("a", b"a", producer="p")
    b = await registry.register("b", b"b", producer="p",
                                depends_on=(a.artifact_id,))
    c = await registry.register("c", b"c", producer="p",
                                depends_on=(b.artifact_id,))
    closure = await registry.dependency_closure(c.artifact_id)
    # Deepest first: a before b.
    assert closure == [a.artifact_id, b.artifact_id]
    assert await registry.dependents(a.artifact_id) == [b.artifact_id]


async def test_unknown_dependency_rejected(registry) -> None:
    with pytest.raises(ArtifactError, match="unknown dependency"):
        await registry.register("x", b"data", producer="p",
                                depends_on=("does-not-exist",))
