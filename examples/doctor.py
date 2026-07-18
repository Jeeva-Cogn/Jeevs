"""``jeevs doctor`` — an installation / environment checker.

Run this first on a fresh clone: it verifies the Python version, that the
package imports, which optional extras are installed, and that a state
directory is writable — then prints clear guidance. It is the troubleshooting
entry point referenced by the cookbook.

    python -m examples.doctor
"""

from __future__ import annotations

import importlib
import sys
import tempfile
from pathlib import Path
from typing import Any

_MIN_PY = (3, 11)
_OPTIONAL = {
    "api": ["fastapi", "uvicorn"],
    "providers": ["anthropic", "httpx"],
}


def diagnose() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    py_ok = sys.version_info[:2] >= _MIN_PY
    checks.append({
        "check": "python-version",
        "ok": py_ok,
        "detail": f"{sys.version_info.major}.{sys.version_info.minor} "
                  f"(need >= {_MIN_PY[0]}.{_MIN_PY[1]})",
    })

    try:
        import jeevs
        core_ok = True
        detail = f"jeevs {jeevs.__version__}"
    except Exception as exc:  # noqa: BLE001
        core_ok = False
        detail = str(exc)
    checks.append({"check": "core-import", "ok": core_ok, "detail": detail})

    for extra, modules in _OPTIONAL.items():
        present = []
        missing = []
        for mod in modules:
            try:
                importlib.import_module(mod)
                present.append(mod)
            except ImportError:
                missing.append(mod)
        checks.append({
            "check": f"extra:{extra}",
            "ok": True,  # optional — absence is informational, not a failure
            "detail": (f"installed {present}" if not missing
                       else f"not installed (pip install 'jeevs[{extra}]'): {missing}"),
        })

    try:
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe"
            probe.write_text("ok", encoding="utf-8")
            writable = probe.read_text(encoding="utf-8") == "ok"
    except OSError as exc:
        writable = False
        checks.append({"check": "state-writable", "ok": False, "detail": str(exc)})
    else:
        checks.append({"check": "state-writable", "ok": writable,
                       "detail": "temp state directory is writable"})

    healthy = all(c["ok"] for c in checks)
    return {"healthy": healthy, "checks": checks}


def render(report: dict[str, Any]) -> str:
    lines = ["jeevs doctor", "=" * 40]
    for check in report["checks"]:
        mark = "✓" if check["ok"] else "✗"
        lines.append(f"  {mark} {check['check']:18s} {check['detail']}")
    lines.append("")
    lines.append("All good — you're ready to go." if report["healthy"]
                 else "Some checks need attention (see above).")
    return "\n".join(lines) + "\n"


def main() -> dict[str, Any]:
    report = diagnose()
    print(render(report))
    return report


if __name__ == "__main__":
    sys.exit(0 if main()["healthy"] else 1)
