"""Content-addressed artifact storage — the storage abstraction.

An :class:`ArtifactBlobStore` stores and retrieves bytes by their content
hash, so identical content is stored once (deduplication) and integrity is
verifiable (the address *is* the hash). Two real backends ship: a
filesystem store (bytes under a root, sharded by hash prefix) and a
KV-backed store over the frozen persistence layer. Remote object storage
(S3/GCS/…) is a documented seam behind the same protocol — a protocol is a
deliverable; untestable "real" cloud code is not.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Protocol

from jeevs.persistence import KeyValueStore
from jeevs.security.crypto import sha256_hex

_BLOB_NS = "artifact-blobs"


class ArtifactBlobStore(Protocol):
    async def put(self, content: bytes) -> str:
        """Store bytes; returns their content hash (the address)."""
        ...

    async def get(self, content_hash: str) -> bytes | None: ...

    async def exists(self, content_hash: str) -> bool: ...


class FileArtifactBlobStore:
    """Bytes under ``<root>/<hash[:2]>/<hash>``; sharded, deduplicated."""

    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    def _path(self, content_hash: str) -> Path:
        return self._root / content_hash[:2] / content_hash

    async def put(self, content: bytes) -> str:
        digest = sha256_hex(content)
        path = self._path(digest)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(content)
            tmp.replace(path)
        return digest

    async def get(self, content_hash: str) -> bytes | None:
        path = self._path(content_hash)
        return path.read_bytes() if path.is_file() else None

    async def exists(self, content_hash: str) -> bool:
        return self._path(content_hash).is_file()


class KvArtifactBlobStore:
    """Blobs in the KV layer (base64), content-addressed and deduplicated."""

    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    async def put(self, content: bytes) -> str:
        digest = sha256_hex(content)
        if not await self._kv.get(_BLOB_NS, digest):
            await self._kv.put(_BLOB_NS, digest,
                               {"b64": base64.b64encode(content).decode()})
        return digest

    async def get(self, content_hash: str) -> bytes | None:
        doc = await self._kv.get(_BLOB_NS, content_hash)
        return base64.b64decode(doc["b64"]) if doc else None

    async def exists(self, content_hash: str) -> bool:
        return await self._kv.get(_BLOB_NS, content_hash) is not None
