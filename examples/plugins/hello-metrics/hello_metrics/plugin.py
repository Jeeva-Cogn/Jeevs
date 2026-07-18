"""Entry point for the Hello Metrics plugin."""

from __future__ import annotations

from typing import Any


def activate(context: Any) -> None:
    """Called when the plugin is loaded. Register capabilities here.

    ``context`` exposes the seams this plugin declared in ``capabilities``
    (hooks, events, metrics, ...). A plugin may only tighten governance,
    never loosen it."""
    # Example: emit a custom metric when the plugin activates.
    metrics = getattr(context, "metrics", None)
    if metrics is not None:
        metrics.count("hello_metrics.activations", 1.0)


def deactivate(context: Any) -> None:
    """Called when the plugin is unloaded. Release resources here."""
