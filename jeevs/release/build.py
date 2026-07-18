"""Reproducible build manifests and signed artifacts.

A build manifest is the sorted SHA-256 of every shipped source file plus a
single deterministic aggregate hash over those entries. Two checkouts of the
same tree produce byte-identical manifests — that is what "reproducible" means
here, and it is verifiable, not asserted. The manifest can be signed with
Ed25519 (via :mod:`jeevs.security.crypto`) and later verified against a public
key, giving tamper-evident release artifacts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jeevs.security.crypto import sha256_hex, sign_bytes, verify_bytes

# Only ship real source; never hash caches or VCS metadata.
_INCLUDE_SUFFIXES = {".py", ".yaml", ".yml", ".toml", ".md", ".json", ".tpl",
                     ".cfg", ".ini", "Dockerfile"}
_SKIP_DIRS = {".git", "__pycache__", ".mypy_cache", ".pytest_cache",
              ".ruff_cache", ".venv", "venv", "node_modules", "dist", "build",
              ".egg-info"}


def _iter_files(root: Path, include: tuple[str, ...]) -> list[Path]:
    out: list[Path] = []
    for base in include:
        target = root / base
        if target.is_file():
            out.append(target)
        elif target.is_dir():
            for path in target.rglob("*"):
                if path.is_dir():
                    continue
                if any(part in _SKIP_DIRS or part.endswith(".egg-info")
                       for part in path.parts):
                    continue
                if path.suffix in _INCLUDE_SUFFIXES or path.name == "Dockerfile":
                    out.append(path)
    return out


@dataclass(frozen=True, slots=True)
class BuildManifest:
    root: str
    files: tuple[tuple[str, str], ...]     # (relative_path, sha256) sorted
    aggregate_hash: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "file_count": len(self.files),
            "aggregate_hash": self.aggregate_hash,
            "files": [{"path": p, "sha256": h} for p, h in self.files],
        }

    def canonical_bytes(self) -> bytes:
        """Deterministic bytes a signature is computed over."""
        payload = {"aggregate_hash": self.aggregate_hash,
                   "files": [[p, h] for p, h in self.files]}
        return json.dumps(payload, sort_keys=True,
                          separators=(",", ":")).encode()

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)


def build_manifest(root: Path,
                   include: tuple[str, ...] = ("jeevs", "deploy", "examples",
                                               "pyproject.toml", "README.md")
                   ) -> BuildManifest:
    """Compute a reproducible manifest of the tree under ``root``."""
    root = root.resolve()
    entries: list[tuple[str, str]] = []
    for path in _iter_files(root, include):
        rel = path.relative_to(root).as_posix()
        entries.append((rel, sha256_hex(path.read_bytes())))
    entries.sort()
    aggregate = sha256_hex(
        "\n".join(f"{p}:{h}" for p, h in entries).encode())
    return BuildManifest(root=str(root), files=tuple(entries),
                         aggregate_hash=aggregate)


def sign_manifest(manifest: BuildManifest, private_hex: str) -> str:
    """Ed25519-sign a manifest's canonical bytes; returns the hex signature."""
    return sign_bytes(private_hex, manifest.canonical_bytes())


def verify_manifest(manifest: BuildManifest, signature_hex: str,
                    public_hex: str) -> bool:
    """Verify a manifest signature against a public key."""
    return verify_bytes(public_hex, manifest.canonical_bytes(), signature_hex)
