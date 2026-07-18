"""Release engineering must be verifiable: reproducible builds, real SBOM,
working signatures, correct version precedence.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jeevs.release import (
    BuildManifest,
    Changelog,
    ReleaseEntry,
    Version,
    VersionError,
    build_manifest,
    component_count,
    current_version,
    generate_sbom,
    precedes,
    sign_manifest,
    verify_manifest,
)
from jeevs.security import generate_ed25519_keypair

_REPO = Path(__file__).resolve().parents[2]


# -- versioning --------------------------------------------------------------

def test_version_parses_and_renders() -> None:
    v = Version.parse("1.2.3")
    assert (v.major, v.minor, v.patch) == (1, 2, 3)
    assert str(v) == "1.2.3"
    assert not v.is_prerelease


def test_version_prerelease_and_rc() -> None:
    v = Version.parse("1.0.0-rc1")
    assert v.is_prerelease
    assert v.is_release_candidate
    assert str(v.finalize()) == "1.0.0"


@pytest.mark.parametrize("bad", ["1.0", "x.y.z", "1.0.0.0", "", "01.0.0"])
def test_version_rejects_malformed(bad: str) -> None:
    with pytest.raises(VersionError):
        Version.parse(bad)


def test_version_bumps() -> None:
    v = Version.parse("1.2.3")
    assert str(v.bump_major()) == "2.0.0"
    assert str(v.bump_minor()) == "1.3.0"
    assert str(v.bump_patch()) == "1.2.4"


def test_prerelease_precedes_final_release() -> None:
    assert precedes("1.0.0-rc1", "1.0.0")
    assert precedes("1.0.0-rc1", "1.0.0-rc2")
    assert precedes("1.0.0", "1.1.0")
    assert not precedes("1.0.0", "1.0.0-rc1")


def test_current_version_matches_package() -> None:
    from jeevs import __version__
    assert str(current_version()) == __version__


# -- SBOM --------------------------------------------------------------------

def test_sbom_is_cyclonedx_and_lists_core_deps() -> None:
    sbom = generate_sbom()
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["metadata"]["component"]["name"] == "jeevs"
    names = {c["name"].lower() for c in sbom["components"]}
    assert "pydantic" in names
    assert component_count() == len(sbom["components"])
    # Every component has a version and a purl.
    for component in sbom["components"]:
        assert component["version"]
        assert component["purl"].startswith("pkg:pypi/")


def test_sbom_is_json_serializable() -> None:
    from jeevs.release import sbom_json
    doc = json.loads(sbom_json())
    assert doc["specVersion"]


# -- reproducible build ------------------------------------------------------

def test_build_manifest_is_reproducible() -> None:
    a = build_manifest(_REPO)
    b = build_manifest(_REPO)
    assert a.aggregate_hash == b.aggregate_hash
    assert a.files == b.files
    assert len(a.files) > 100          # it actually hashed the tree


def test_build_manifest_detects_a_change(tmp_path) -> None:
    (tmp_path / "jeevs").mkdir()
    src = tmp_path / "jeevs" / "mod.py"
    src.write_text("x = 1\n", encoding="utf-8")
    first = build_manifest(tmp_path, include=("jeevs",))
    src.write_text("x = 2\n", encoding="utf-8")
    second = build_manifest(tmp_path, include=("jeevs",))
    assert first.aggregate_hash != second.aggregate_hash


def test_build_manifest_signature_roundtrip() -> None:
    manifest = build_manifest(_REPO)
    private_key, public_key = generate_ed25519_keypair()
    signature = sign_manifest(manifest, private_key)
    assert verify_manifest(manifest, signature, public_key)
    # A different key does not verify.
    _, other_public = generate_ed25519_keypair()
    assert not verify_manifest(manifest, signature, other_public)


def test_tampered_manifest_fails_verification() -> None:
    manifest = build_manifest(_REPO)
    private_key, public_key = generate_ed25519_keypair()
    signature = sign_manifest(manifest, private_key)
    tampered = BuildManifest(root=manifest.root,
                             files=manifest.files[:-1],
                             aggregate_hash=manifest.aggregate_hash)
    assert not verify_manifest(tampered, signature, public_key)


# -- changelog ---------------------------------------------------------------

def test_changelog_renders_and_extracts_release_notes() -> None:
    changelog = Changelog(entries=(
        ReleaseEntry(version="1.0.0-rc1", date="2026-07-18",
                     added=("Production certification",),
                     security=("Signed build manifests",)),
        ReleaseEntry(version="0.9.0", date="2026-07-01",
                     changed=("Faster scheduler",)),
    ))
    rendered = changelog.render()
    assert "# Changelog" in rendered
    assert "1.0.0-rc1" in rendered and "0.9.0" in rendered

    notes = changelog.release_notes("1.0.0-rc1")
    assert "Production certification" in notes
    assert "### Security" in notes
    with pytest.raises(KeyError):
        changelog.release_notes("2.0.0")


def test_committed_changelog_exists_and_parses() -> None:
    changelog = _REPO / "CHANGELOG.md"
    assert changelog.is_file(), "CHANGELOG.md must be committed"
    text = changelog.read_text(encoding="utf-8")
    assert "# Changelog" in text
    assert "1.0.0-rc1" in text
