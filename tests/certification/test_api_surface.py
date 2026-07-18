"""Every public symbol Jeevs promises must actually resolve.

The compatibility baseline (``api_baseline.json``) is the public API contract.
This test parametrizes over every ``(module, symbol)`` pair in it and asserts
the symbol is importable from that module — the granular backward-compatibility
guarantee that a broken re-export or a renamed export fails CI immediately,
per-symbol, not just in aggregate.
"""

from __future__ import annotations

import importlib

import pytest

from jeevs.certification.compatibility import load_baseline, public_surface

_BASELINE = load_baseline()
_PAIRS = [(module, symbol)
          for module, symbols in sorted(_BASELINE.items())
          for symbol in symbols]


def test_baseline_is_present() -> None:
    assert _BASELINE, "api_baseline.json must be committed"
    assert _PAIRS, "the baseline must enumerate public symbols"


@pytest.mark.parametrize("module_name,symbol", _PAIRS,
                         ids=[f"{m}:{s}" for m, s in _PAIRS])
def test_public_symbol_is_importable(module_name: str, symbol: str) -> None:
    module = importlib.import_module(module_name)
    assert hasattr(module, symbol), (
        f"{module_name}.{symbol} is promised by the API baseline but missing")


def test_live_surface_still_covers_the_baseline() -> None:
    live = public_surface()
    for module, symbols in _BASELINE.items():
        missing = set(symbols) - set(live.get(module, []))
        assert not missing, f"{module} dropped public symbols: {sorted(missing)}"
