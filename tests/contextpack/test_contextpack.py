"""Repository context packing: budgeting, filtering, redaction, and code map.

These prove the packer is safe and honest — it skips caches/binaries, respects
a token budget, redacts obvious secrets before content leaves the tree, and
produces an accurate Python code map.
"""

from __future__ import annotations

import json

import pytest

from jeevs.contextpack import PackOptions, estimate_tokens, pack_repository


# Assemble fake secrets at runtime so this test file's *source* contains no
# literal secret pattern the repo-wide secret scanner would (correctly) flag.
_FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"           # AKIA + 16 chars
_FAKE_TOKEN = "abcd1234" + "efgh5678ijkl"          # 20 chars


@pytest.fixture
def sample_repo(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text(
        "import os\nfrom pathlib import Path\n\n"
        "def hello():\n    return 1\n\nclass Widget:\n    pass\n",
        encoding="utf-8")
    (tmp_path / "README.md").write_text("# Sample\nHello.\n", encoding="utf-8")
    (tmp_path / "creds.py").write_text(
        f'AWS = "{_FAKE_AWS}"\napi_key = "{_FAKE_TOKEN}"\n', encoding="utf-8")
    (tmp_path / "image.bin").write_bytes(b"\x00\x01\x02\x03" * 64)
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "junk.pyc").write_text("noise", encoding="utf-8")
    return tmp_path


def test_estimate_tokens_is_monotonic_and_approximate() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 400) == 100
    assert estimate_tokens("x" * 100) < estimate_tokens("x" * 200)


def test_packs_text_files_and_builds_code_map(sample_repo) -> None:
    bundle = pack_repository(sample_repo)
    paths = {f.path for f in bundle.files}
    assert "pkg/mod.py" in paths
    assert "README.md" in paths

    mod = next(m for m in bundle.code_map if m.path == "pkg/mod.py")
    assert set(mod.imports) == {"os", "pathlib"}
    assert set(mod.symbols) == {"hello", "Widget"}


def test_skips_caches_and_binaries(sample_repo) -> None:
    bundle = pack_repository(sample_repo)
    packed = {f.path for f in bundle.files}
    # __pycache__ is never even a candidate; the binary is skipped with a reason.
    assert not any("__pycache__" in p for p in packed)
    reasons = {s.path: s.reason for s in bundle.skipped}
    assert "image.bin" in reasons
    assert reasons["image.bin"] in ("binary", "non-text extension")


def test_redacts_secrets_before_output(sample_repo) -> None:
    bundle = pack_repository(sample_repo)
    creds = next(f for f in bundle.files if f.path == "creds.py")
    assert creds.redacted
    assert "AKIA" not in creds.content
    assert _FAKE_TOKEN not in creds.content
    assert "[REDACTED]" in creds.content
    # And nothing secret survives into the rendered bundle.
    rendered = bundle.render()
    assert "AKIA" not in rendered
    assert _FAKE_TOKEN not in rendered


def test_redaction_can_be_disabled(sample_repo) -> None:
    bundle = pack_repository(sample_repo, PackOptions(redact_secrets=False))
    creds = next(f for f in bundle.files if f.path == "creds.py")
    assert not creds.redacted
    assert _FAKE_AWS in creds.content


def test_token_budget_truncates(sample_repo) -> None:
    unlimited = pack_repository(sample_repo, PackOptions(token_budget=1_000_000))
    assert not unlimited.truncated
    tiny = pack_repository(sample_repo, PackOptions(token_budget=5))
    assert tiny.truncated
    assert tiny.total_tokens <= 5
    assert len(tiny.files) < len(unlimited.files)
    assert any(s.reason == "token budget reached" for s in tiny.skipped)


def test_include_exclude_globs(sample_repo) -> None:
    only_py = pack_repository(sample_repo, PackOptions(include=("*.py",)))
    assert {f.path for f in only_py.files} <= {"creds.py"} | {
        f.path for f in only_py.files if f.path.endswith(".py")}
    assert all(f.path.endswith(".py") for f in only_py.files)

    no_creds = pack_repository(sample_repo, PackOptions(exclude=("creds.py",)))
    assert "creds.py" not in {f.path for f in no_creds.files}


def test_bundle_is_serializable_and_has_tree(sample_repo) -> None:
    bundle = pack_repository(sample_repo)
    doc = json.loads(json.dumps(bundle.as_dict()))
    assert doc["file_count"] == len(bundle.files)
    assert doc["total_tokens"] == bundle.total_tokens
    assert bundle.tree()                       # non-empty tree
    assert "Directory tree" in bundle.render()


def test_packs_this_repository_within_budget() -> None:
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    bundle = pack_repository(repo, PackOptions(token_budget=200_000))
    assert len(bundle.files) > 50          # real repo, many files
    assert bundle.total_tokens <= 200_000
    # The code map covers the jeevs package.
    assert any(m.path.startswith("jeevs/") for m in bundle.code_map)
    # No *actual* AWS key (AKIA + 16 valid chars) leaks. The literal regex
    # pattern text "AKIA[0-9A-Z]{16}" in the source is not a key and is
    # correctly left intact.
    import re
    assert not re.search(r"AKIA[0-9A-Z]{16}", bundle.render())
