"""A small, honest benchmark harness.

Every number this produces is *measured* on the machine that runs it — there
are no hard-coded results. A benchmark runs a warm-up phase (to exclude
first-call import/JIT/allocation costs), then a measured phase, and reports
the real distribution (min / mean / median / p95 / max) plus throughput. The
report captures the environment so results are interpreted honestly:
absolute latencies are machine-dependent; the harness guarantees reproducible
*methodology*, not reproducible nanoseconds.
"""

from __future__ import annotations

import asyncio
import inspect
import platform
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    name: str
    iterations: int
    warmup: int
    min_s: float
    mean_s: float
    median_s: float
    p95_s: float
    max_s: float
    ops_per_sec: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "iterations": self.iterations,
            "warmup": self.warmup,
            "seconds": {
                "min": self.min_s, "mean": self.mean_s, "median": self.median_s,
                "p95": self.p95_s, "max": self.max_s,
            },
            "ops_per_sec": self.ops_per_sec,
            "metadata": self.metadata,
        }


def _percentile(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    k = max(0, min(len(ordered) - 1, round((pct / 100.0) * (len(ordered) - 1))))
    return ordered[k]


def _summarize(name: str, samples: list[float], warmup: int,
               metadata: dict[str, Any]) -> BenchmarkResult:
    total = sum(samples)
    ops = (len(samples) / total) if total > 0 else 0.0
    return BenchmarkResult(
        name=name,
        iterations=len(samples),
        warmup=warmup,
        min_s=min(samples),
        mean_s=statistics.fmean(samples),
        median_s=statistics.median(samples),
        p95_s=_percentile(samples, 95),
        max_s=max(samples),
        ops_per_sec=ops,
        metadata=metadata,
    )


def measure(name: str, fn: Callable[[], Any], *, iterations: int = 100,
            warmup: int = 10, metadata: dict[str, Any] | None = None
            ) -> BenchmarkResult:
    """Time a sync callable. Each call is one measured operation."""
    for _ in range(warmup):
        fn()
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - start)
    return _summarize(name, samples, warmup, metadata or {})


async def measure_async(name: str, fn: Callable[[], Any], *,
                        iterations: int = 100, warmup: int = 10,
                        metadata: dict[str, Any] | None = None
                        ) -> BenchmarkResult:
    """Time an async callable (a zero-arg function returning an awaitable)."""
    for _ in range(warmup):
        await fn()
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        await fn()
        samples.append(time.perf_counter() - start)
    return _summarize(name, samples, warmup, metadata or {})


def run(name: str, fn: Callable[[], Any], *, iterations: int = 100,
        warmup: int = 10, metadata: dict[str, Any] | None = None
        ) -> BenchmarkResult:
    """Measure either a sync or an async callable — dispatches on the result."""
    if inspect.iscoroutinefunction(fn):
        return asyncio.run(measure_async(
            name, fn, iterations=iterations, warmup=warmup, metadata=metadata))
    return measure(name, fn, iterations=iterations, warmup=warmup,
                   metadata=metadata)


def environment() -> dict[str, Any]:
    """The machine context that makes a benchmark report interpretable."""
    return {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "processor": platform.processor() or "unknown",
        "captured_at": datetime.now(UTC).isoformat(),
    }


@dataclass(frozen=True, slots=True)
class BenchmarkReport:
    results: tuple[BenchmarkResult, ...]
    env: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "suite": "benchmarks",
            "environment": self.env,
            "note": ("Absolute latencies are machine-dependent; the harness "
                     "guarantees reproducible methodology, not identical "
                     "nanoseconds across machines."),
            "results": [r.as_dict() for r in self.results],
        }

    def to_json(self, *, indent: int = 2) -> str:
        import json
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)
