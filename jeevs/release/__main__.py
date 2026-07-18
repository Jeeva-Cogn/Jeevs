"""Generate release artifacts from the command line.

    python -m jeevs.release -o release/     # SBOM + build manifest (+signature)

Writes ``sbom.json`` and ``build-manifest.json``; if ``JEEVS_SIGNING_KEY`` (a
hex Ed25519 private key) is set, also writes ``build-manifest.sig``.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from jeevs.release.build import build_manifest, sign_manifest
from jeevs.release.sbom import sbom_json
from jeevs.release.versioning import current_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.release")
    parser.add_argument("-o", "--output", type=Path, default=Path("release"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)

    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "sbom.json").write_text(sbom_json() + "\n", encoding="utf-8")

    manifest = build_manifest(args.root)
    (args.output / "build-manifest.json").write_text(
        manifest.to_json() + "\n", encoding="utf-8")

    signing_key = os.environ.get("JEEVS_SIGNING_KEY", "")
    if signing_key:
        signature = sign_manifest(manifest, signing_key)
        (args.output / "build-manifest.sig").write_text(
            signature + "\n", encoding="utf-8")

    print(f"jeevs {current_version()}: wrote release artifacts to {args.output} "
          f"({len(manifest.files)} files, aggregate {manifest.aggregate_hash[:16]}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
