"""Runnable Jeevs examples — every one executes in CI.

Each module exposes a ``main()`` (async or sync) that exercises a real Jeevs
API end to end and returns a small result dict. They run with no API key and
no external services, so they double as living documentation and as tests:
``tests/examples/`` imports each ``main`` and asserts it succeeds. If an
example in the cookbook stops working, CI goes red.

Run any example directly, e.g.::

    python -m examples.distributed_queue
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from typing import Any

EXAMPLES: tuple[str, ...] = (
    "quickstart",
    "distributed_queue",
    "workflow_definition",
    "memory_recall",
    "scheduler_jobs",
    "security_signed_request",
    "artifact_provenance",
    "plugin_manifest",
    "observability_dashboard",
    "prime_daily",
)


def run(main: Callable[[], Any]) -> Any:
    """Run an example's ``main`` whether it is sync or async."""
    if inspect.iscoroutinefunction(main):
        return asyncio.run(main())
    return main()
