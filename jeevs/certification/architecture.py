"""Architecture-invariant certification.

These checks prove the structural promises the whole system rests on: the
kernel's boot manifest is internally consistent, every subsystem package
actually imports, the frozen layering holds (frozen subsystems never import
the later layers that compose them), and the import graph among the top-level
packages is acyclic. All checks are static or import-only — none needs an API
key or a running platform.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

from jeevs import SUBSYSTEM_BOOT_ORDER, __version__
from jeevs.certification.reports import CertificationReport, CheckResult, _f, _p

_PKG_ROOT = Path(__file__).resolve().parents[1]

# Layers that compose the frozen core. A frozen subsystem importing one of
# these would invert the dependency arrow the architecture depends on.
_LATER_LAYERS = frozenset({
    "autonomy", "distributed", "collaboration", "artifacts", "security",
    "api", "platform", "providers", "cloud", "certification",
})
# The frozen kernel/subsystem core (Phases 1-3) that must not depend upward.
_FROZEN_CORE = tuple(SUBSYSTEM_BOOT_ORDER) + ("kernel",)


def _top_package(module: str) -> str | None:
    """The ``jeevs.<top>`` package a dotted module name refers to."""
    parts = module.split(".")
    if len(parts) >= 2 and parts[0] == "jeevs":
        return parts[1]
    return None


def _imported_packages(pkg_dir: Path) -> set[str]:
    """Every ``jeevs.<top>`` package imported anywhere under ``pkg_dir``."""
    found: set[str] = set()
    for py in pkg_dir.rglob("*.py"):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                top = _top_package(node.module)
                if top:
                    found.add(top)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    top = _top_package(alias.name)
                    if top:
                        found.add(top)
    return found


def check_version() -> CheckResult:
    parts = __version__.split(".")
    ok = len(parts) >= 2 and all(p.split("-")[0].isdigit() for p in parts[:3])
    if ok:
        return _p("version", f"__version__ is semver-shaped ({__version__})",
                  version=__version__)
    return _f("version", f"__version__ {__version__!r} is not semver-shaped",
              version=__version__)


def check_boot_order_importable() -> CheckResult:
    missing = []
    for name in SUBSYSTEM_BOOT_ORDER:
        try:
            importlib.import_module(f"jeevs.{name}")
        except Exception as exc:  # noqa: BLE001 — record, don't abort
            missing.append({"subsystem": name, "error": str(exc)})
    if missing:
        return _f("boot-order-importable",
                  f"{len(missing)} subsystem package(s) failed to import",
                  failures=missing)
    return _p("boot-order-importable",
              f"all {len(SUBSYSTEM_BOOT_ORDER)} subsystem packages import",
              subsystems=list(SUBSYSTEM_BOOT_ORDER))


def check_boot_order_registry() -> CheckResult:
    """The kernel registry admits exactly the boot-manifest names."""
    from jeevs.kernel.registry import SubsystemRegistry, UnknownSubsystemError

    class _Stub:
        def __init__(self, name: str) -> None:
            self.name = name

    registry = SubsystemRegistry()
    for name in SUBSYSTEM_BOOT_ORDER:
        registry.register(_Stub(name))  # type: ignore[arg-type]
    try:
        registry.register(_Stub("not-a-real-subsystem"))  # type: ignore[arg-type]
    except UnknownSubsystemError:
        rejected = True
    else:
        rejected = False
    if not rejected:
        return _f("boot-order-registry",
                  "registry accepted a name outside SUBSYSTEM_BOOT_ORDER")
    ordered = [s.name for s in registry.boot_sequence()]
    if tuple(ordered) != SUBSYSTEM_BOOT_ORDER:
        return _f("boot-order-registry",
                  "boot_sequence() does not match SUBSYSTEM_BOOT_ORDER",
                  expected=list(SUBSYSTEM_BOOT_ORDER), actual=ordered)
    return _p("boot-order-registry",
              "registry enforces the boot manifest and preserves order")


def check_frozen_layering() -> CheckResult:
    """Frozen core subsystems must not import the later composing layers."""
    violations = []
    for name in _FROZEN_CORE:
        pkg_dir = _PKG_ROOT / name
        if not pkg_dir.is_dir():
            continue
        upward = _imported_packages(pkg_dir) & _LATER_LAYERS
        for target in sorted(upward):
            violations.append({"package": name, "imports": target})
    if violations:
        return _f("frozen-layering",
                  f"{len(violations)} upward dependency violation(s)",
                  violations=violations)
    return _p("frozen-layering",
              "no frozen subsystem imports a later composing layer",
              checked=list(_FROZEN_CORE))


def check_acyclic_dependencies() -> CheckResult:
    """The import graph among top-level jeevs packages has no cycles."""
    packages = [p.name for p in _PKG_ROOT.iterdir()
                if p.is_dir() and (p / "__init__.py").exists()]
    graph = {name: _imported_packages(_PKG_ROOT / name) & set(packages) - {name}
             for name in packages}

    # Iterative DFS cycle detection with a recorded path.
    WHITE, GREY, BLACK = 0, 1, 2
    color = {n: WHITE for n in packages}
    cycle: list[str] = []

    def visit(start: str) -> bool:
        stack: list[tuple[str, list[str]]] = [(start, [start])]
        color[start] = GREY
        while stack:
            node, path = stack[-1]
            advanced = False
            for nxt in sorted(graph.get(node, ())):
                if color[nxt] == GREY and nxt in path:
                    cycle.extend(path[path.index(nxt):] + [nxt])
                    return True
                if color[nxt] == WHITE:
                    color[nxt] = GREY
                    stack.append((nxt, path + [nxt]))
                    advanced = True
                    break
            if not advanced:
                color[node] = BLACK
                stack.pop()
        return False

    for name in sorted(packages):
        if color[name] == WHITE and visit(name):
            return _f("acyclic-dependencies",
                      "import cycle detected among top-level packages",
                      cycle=cycle)
    return _p("acyclic-dependencies",
              f"no import cycles among {len(packages)} top-level packages",
              packages=sorted(packages))


def certify_architecture() -> CertificationReport:
    return CertificationReport.of("architecture", [
        check_version(),
        check_boot_order_importable(),
        check_boot_order_registry(),
        check_frozen_layering(),
        check_acyclic_dependencies(),
    ])
