"""Typed extension hub: validation, kinds, dependencies, hot unload."""

import pytest

from jeevs.plugins import (
    ExtensionError,
    ExtensionHub,
    ExtensionKind,
    ExtensionManifest,
)


class FakeReviewer:
    kind = "tests"

    async def run(self, workspace):  # noqa: ANN001 - protocol shape
        raise NotImplementedError


class FakeTool:
    name = "fake-tool"

    def capabilities(self):
        return ("x",)

    async def invoke(self, operation, **kwargs):  # noqa: ANN001
        raise NotImplementedError


def manifest(ext_id: str, kind: ExtensionKind, **overrides) -> ExtensionManifest:
    defaults = dict(
        extension_id=ext_id, kind=kind, version="1.0.0",
        description="a test extension", documentation="usage: none",
    )
    defaults.update(overrides)
    return ExtensionManifest(**defaults)


def test_load_validates_the_kind_contract() -> None:
    hub = ExtensionHub()
    hub.load(manifest("reviewer-x", ExtensionKind.REVIEWER), FakeReviewer())
    assert hub.get("reviewer-x").kind == "tests"
    assert [e.manifest.extension_id
            for e in hub.by_kind(ExtensionKind.REVIEWER)] == ["reviewer-x"]

    with pytest.raises(ExtensionError, match="missing: \\['kind', 'run'\\]"):
        hub.load(manifest("bad-reviewer", ExtensionKind.REVIEWER), FakeTool())


def test_validation_names_every_problem() -> None:
    hub = ExtensionHub()
    with pytest.raises(ExtensionError) as excinfo:
        hub.load(
            ExtensionManifest(
                extension_id="broken", kind=ExtensionKind.TOOL_ADAPTER,
                version="not-semver", description="", documentation="",
                permissions=("net:admin",),
                dependencies=("missing-dep",),
                compatible_with="9.0",
            ),
            object(),
        )
    message = str(excinfo.value)
    assert "not semver" in message
    assert "permissions not granted" in message
    assert "unresolved dependencies" in message
    assert "major versions differ" in message
    assert "documentation are both required" in message
    assert "does not satisfy the tool-adapter contract" in message


def test_permissions_must_be_granted() -> None:
    hub = ExtensionHub(granted_permissions=frozenset({"vcs:read"}))
    hub.load(
        manifest("tool-ok", ExtensionKind.TOOL_ADAPTER,
                 permissions=("vcs:read",)),
        FakeTool(),
    )
    with pytest.raises(ExtensionError, match="vcs:write"):
        hub.load(
            manifest("tool-greedy", ExtensionKind.TOOL_ADAPTER,
                     permissions=("vcs:write",)),
            FakeTool(),
        )


def test_dependencies_and_hot_unload() -> None:
    hub = ExtensionHub()
    detached: list[str] = []
    hub.load(manifest("base", ExtensionKind.GENERATOR),
             type("Gen", (), {"generate": lambda self: None})(),
             detach=lambda: detached.append("base"))
    hub.load(manifest("on-top", ExtensionKind.REVIEWER,
                      dependencies=("base",)), FakeReviewer())

    # A depended-on extension refuses to unload first.
    with pytest.raises(ExtensionError, match="depended on by on-top"):
        hub.unload("base")

    hub.unload("on-top")
    hub.unload("base")
    assert detached == ["base"]  # the detach callable really ran
    with pytest.raises(ExtensionError, match="unknown extension"):
        hub.get("base")


def test_duplicate_ids_rejected_and_catalog_lists() -> None:
    hub = ExtensionHub()
    hub.load(manifest("gen", ExtensionKind.GENERATOR),
             type("Gen", (), {"generate": lambda self: None})())
    with pytest.raises(ExtensionError, match="already loaded"):
        hub.load(manifest("gen", ExtensionKind.GENERATOR),
                 type("Gen", (), {"generate": lambda self: None})())
    catalog = hub.catalog()
    assert catalog[0]["extension_id"] == "gen"
    assert catalog[0]["kind"] == "generator"
