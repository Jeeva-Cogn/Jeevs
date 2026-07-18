"""Artifact registry — versioning, provenance, signatures, lifecycle, deps.

An artifact is a named, versioned, content-addressed blob with metadata:
who produced it, from which inputs (provenance), which other artifacts it
depends on, an optional Ed25519 signature, and a lifecycle state. The
registry stores metadata over the frozen KV layer and content through an
:class:`ArtifactBlobStore`; identical content is deduplicated by hash.

Everything real: hashes are SHA-256 of the bytes, signatures are Ed25519
over the canonical metadata (:mod:`jeevs.security.crypto`), versions
auto-increment per name, and the dependency graph is validated (unknown or
cyclic dependencies are rejected).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from jeevs.artifacts.store import ArtifactBlobStore
from jeevs.persistence import KeyValueStore
from jeevs.security.crypto import sign_bytes, verify_bytes

_ARTIFACT_NS = "artifact-meta"
_NAME_NS = "artifact-names"


class Lifecycle(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


_TRANSITIONS: dict[Lifecycle, set[Lifecycle]] = {
    Lifecycle.DRAFT: {Lifecycle.PUBLISHED, Lifecycle.ARCHIVED},
    Lifecycle.PUBLISHED: {Lifecycle.DEPRECATED, Lifecycle.ARCHIVED},
    Lifecycle.DEPRECATED: {Lifecycle.ARCHIVED},
    Lifecycle.ARCHIVED: set(),
}


class ArtifactError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Provenance:
    producer: str                        # agent / worker / user id
    inputs: tuple[str, ...] = ()         # source ids or artifact ids consumed
    command: str = ""                    # how it was produced, replayably
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {"producer": self.producer, "inputs": list(self.inputs),
                "command": self.command, "created_at": self.created_at}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Provenance:
        return cls(producer=data["producer"], inputs=tuple(data["inputs"]),
                   command=data["command"], created_at=data["created_at"])


@dataclass(frozen=True, slots=True)
class Artifact:
    artifact_id: str
    name: str
    version: int
    content_hash: str
    size: int
    media_type: str
    lifecycle: str
    provenance: Provenance
    depends_on: tuple[str, ...] = ()
    signature: str = ""
    signer: str = ""

    def canonical_bytes(self) -> bytes:
        """The bytes a signature is computed over — identity + content + deps."""
        return json.dumps({
            "name": self.name, "version": self.version,
            "content_hash": self.content_hash, "size": self.size,
            "media_type": self.media_type,
            "depends_on": sorted(self.depends_on),
            "provenance": self.provenance.as_dict(),
        }, sort_keys=True, separators=(",", ":")).encode()

    def as_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id, "name": self.name,
            "version": self.version, "content_hash": self.content_hash,
            "size": self.size, "media_type": self.media_type,
            "lifecycle": self.lifecycle, "provenance": self.provenance.as_dict(),
            "depends_on": list(self.depends_on), "signature": self.signature,
            "signer": self.signer,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Artifact:
        return cls(
            artifact_id=data["artifact_id"], name=data["name"],
            version=data["version"], content_hash=data["content_hash"],
            size=data["size"], media_type=data["media_type"],
            lifecycle=data["lifecycle"],
            provenance=Provenance.from_dict(data["provenance"]),
            depends_on=tuple(data["depends_on"]), signature=data["signature"],
            signer=data["signer"])


class ArtifactRegistry:
    def __init__(self, kv: KeyValueStore, blobs: ArtifactBlobStore) -> None:
        self._kv = kv
        self._blobs = blobs

    # -- registration -----------------------------------------------------------

    async def register(self, name: str, content: bytes, *,
                       producer: str, media_type: str = "application/octet-stream",
                       inputs: tuple[str, ...] = (), command: str = "",
                       depends_on: tuple[str, ...] = (),
                       sign_with: str | None = None,
                       signer: str = "") -> Artifact:
        for dep in depends_on:
            if await self.get(dep) is None:
                raise ArtifactError(f"unknown dependency {dep!r}")
        content_hash = await self._blobs.put(content)
        version = await self._next_version(name)
        artifact = Artifact(
            artifact_id=uuid.uuid4().hex[:16], name=name, version=version,
            content_hash=content_hash, size=len(content), media_type=media_type,
            lifecycle=Lifecycle.DRAFT,
            provenance=Provenance(producer=producer, inputs=inputs,
                                  command=command),
            depends_on=depends_on)
        if sign_with is not None:
            signature = sign_bytes(sign_with, artifact.canonical_bytes())
            artifact = _with(artifact, signature=signature, signer=signer)
        await self._save(artifact)
        await self._index_name(name, artifact.artifact_id, version)
        return artifact

    async def content(self, artifact_id: str) -> bytes | None:
        artifact = await self.get(artifact_id)
        if artifact is None:
            return None
        return await self._blobs.get(artifact.content_hash)

    async def verify_integrity(self, artifact_id: str) -> bool:
        """Content still hashes to the recorded address."""
        artifact = await self._require(artifact_id)
        content = await self._blobs.get(artifact.content_hash)
        if content is None:
            return False
        from jeevs.security.crypto import sha256_hex
        return sha256_hex(content) == artifact.content_hash

    async def verify_signature(self, artifact_id: str, public_hex: str) -> bool:
        artifact = await self._require(artifact_id)
        if not artifact.signature:
            return False
        return verify_bytes(public_hex, artifact.canonical_bytes(),
                            artifact.signature)

    # -- versioning -------------------------------------------------------------

    async def versions(self, name: str) -> list[Artifact]:
        index = await self._kv.get(_NAME_NS, name)
        if index is None:
            return []
        out = []
        for artifact_id in index["artifact_ids"]:
            artifact = await self.get(artifact_id)
            if artifact is not None:
                out.append(artifact)
        return sorted(out, key=lambda a: a.version)

    async def latest(self, name: str) -> Artifact | None:
        versions = await self.versions(name)
        return versions[-1] if versions else None

    # -- lifecycle --------------------------------------------------------------

    async def transition(self, artifact_id: str, to: Lifecycle) -> Artifact:
        artifact = await self._require(artifact_id)
        current = Lifecycle(artifact.lifecycle)
        if to not in _TRANSITIONS[current]:
            raise ArtifactError(
                f"illegal lifecycle transition {current.value} -> {to.value}")
        updated = _with(artifact, lifecycle=to.value)
        await self._save(updated)
        return updated

    # -- dependency tracking ----------------------------------------------------

    async def dependency_closure(self, artifact_id: str) -> list[str]:
        """All transitive dependencies, deepest first; detects cycles."""
        order: list[str] = []
        visiting: set[str] = set()
        done: set[str] = set()

        async def visit(aid: str) -> None:
            if aid in done:
                return
            if aid in visiting:
                raise ArtifactError(f"dependency cycle at {aid!r}")
            visiting.add(aid)
            artifact = await self._require(aid)
            for dep in artifact.depends_on:
                await visit(dep)
            visiting.discard(aid)
            done.add(aid)
            if aid != artifact_id:
                order.append(aid)

        await visit(artifact_id)
        return order

    async def dependents(self, artifact_id: str) -> list[str]:
        out = []
        for key in await self._kv.keys(_ARTIFACT_NS):
            doc = await self._kv.get(_ARTIFACT_NS, key)
            if doc and artifact_id in doc["depends_on"]:
                out.append(doc["artifact_id"])
        return sorted(out)

    # -- lookups ----------------------------------------------------------------

    async def get(self, artifact_id: str) -> Artifact | None:
        doc = await self._kv.get(_ARTIFACT_NS, artifact_id)
        return Artifact.from_dict(doc) if doc else None

    # -- internals --------------------------------------------------------------

    async def _require(self, artifact_id: str) -> Artifact:
        artifact = await self.get(artifact_id)
        if artifact is None:
            raise ArtifactError(f"no artifact {artifact_id!r}")
        return artifact

    async def _next_version(self, name: str) -> int:
        index = await self._kv.get(_NAME_NS, name)
        return 1 if index is None else index["latest_version"] + 1

    async def _index_name(self, name: str, artifact_id: str,
                          version: int) -> None:
        index = await self._kv.get(_NAME_NS, name) or {"artifact_ids": [],
                                                       "latest_version": 0}
        index["artifact_ids"].append(artifact_id)
        index["latest_version"] = version
        await self._kv.put(_NAME_NS, name, index)

    async def _save(self, artifact: Artifact) -> None:
        await self._kv.put(_ARTIFACT_NS, artifact.artifact_id, artifact.as_dict())


def _with(artifact: Artifact, **changes: Any) -> Artifact:
    data: dict[str, Any] = {
        "artifact_id": artifact.artifact_id, "name": artifact.name,
        "version": artifact.version, "content_hash": artifact.content_hash,
        "size": artifact.size, "media_type": artifact.media_type,
        "lifecycle": artifact.lifecycle, "provenance": artifact.provenance,
        "depends_on": artifact.depends_on, "signature": artifact.signature,
        "signer": artifact.signer,
    }
    data.update(changes)
    return Artifact(**data)
