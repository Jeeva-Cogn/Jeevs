"""Artifacts: register a content-addressed artifact, sign it, verify it.

    python -m examples.artifact_provenance
"""

from __future__ import annotations

from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.artifacts import ArtifactRegistry, KvArtifactBlobStore
    from jeevs.persistence import InMemoryKeyValueStore
    from jeevs.security import generate_ed25519_keypair

    kv = InMemoryKeyValueStore()
    registry = ArtifactRegistry(kv, KvArtifactBlobStore(kv))
    private_key, public_key = generate_ed25519_keypair()

    artifact = await registry.register(
        "build-output", b"the compiled bundle bytes",
        producer="ci/build#42", media_type="application/octet-stream",
        command="make build", sign_with=private_key, signer="ci")

    integrity_ok = await registry.verify_integrity(artifact.artifact_id)
    signature_ok = await registry.verify_signature(
        artifact.artifact_id, public_key)

    result = {
        "artifact_id": artifact.artifact_id,
        "content_hash": artifact.content_hash[:16],
        "version": artifact.version,
        "integrity_ok": integrity_ok,
        "signature_ok": signature_ok,
    }
    print(f"registered {artifact.name} v{artifact.version}; "
          f"integrity={integrity_ok} signature={signature_ok}")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
