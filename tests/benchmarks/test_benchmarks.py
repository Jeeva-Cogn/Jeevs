"""The benchmark harness and laboratory must run and produce honest numbers.

These tests assert *methodology*, not latencies: the harness measures the
right number of iterations, computes a sane distribution, and every real
benchmark completes and reports positive throughput. They deliberately do not
assert absolute timings — that would be fabricating a machine-independent
guarantee the harness explicitly refuses to make.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from jeevs.benchmarks import (
    BenchmarkResult,
    benchmark_names,
    measure,
    measure_async,
    run,
    run_benchmarks,
)
from jeevs.benchmarks.harness import _percentile


def test_measure_runs_exactly_the_requested_iterations() -> None:
    calls = {"n": 0}

    def op() -> None:
        calls["n"] += 1

    result = measure("noop", op, iterations=50, warmup=5)
    assert calls["n"] == 55            # warmup + measured
    assert result.iterations == 50     # only measured samples reported
    assert result.warmup == 5


def test_result_distribution_is_ordered_and_serializable() -> None:
    result = measure("sleepish", lambda: sum(range(100)), iterations=30, warmup=3)
    assert result.min_s <= result.median_s <= result.max_s
    assert result.min_s <= result.p95_s <= result.max_s
    assert result.ops_per_sec > 0
    doc = json.loads(json.dumps(result.as_dict()))
    assert doc["name"] == "sleepish"
    assert set(doc["seconds"]) == {"min", "mean", "median", "p95", "max"}


def test_percentile_bounds() -> None:
    samples = [float(i) for i in range(1, 101)]
    assert _percentile(samples, 0) == 1.0
    assert _percentile(samples, 100) == 100.0
    assert 45.0 <= _percentile(samples, 50) <= 55.0
    assert _percentile([], 95) == 0.0


async def test_measure_async_times_a_coroutine() -> None:
    calls = {"n": 0}

    async def op() -> None:
        calls["n"] += 1
        await asyncio.sleep(0)

    result = await measure_async("async-noop", op, iterations=10, warmup=2)
    assert calls["n"] == 12
    assert result.iterations == 10


def test_run_dispatches_sync_and_async() -> None:
    sync_result = run("s", lambda: None, iterations=5, warmup=1)
    assert isinstance(sync_result, BenchmarkResult)

    async def aop() -> None:
        await asyncio.sleep(0)

    async_result = run("a", aop, iterations=5, warmup=1)
    assert isinstance(async_result, BenchmarkResult)


def test_full_lab_runs_every_benchmark() -> None:
    report = run_benchmarks(scale=5)
    names = {r.name for r in report.results}
    assert names == set(benchmark_names())
    for result in report.results:
        assert result.iterations >= 1
        assert result.ops_per_sec > 0
        assert result.max_s >= result.min_s >= 0
    # The report is honest about machine dependence.
    assert "machine-dependent" in report.as_dict()["note"]
    assert report.env["python"]


@pytest.mark.parametrize("name", benchmark_names())
def test_each_benchmark_reports_positive_throughput(name: str) -> None:
    report = run_benchmarks(scale=3, selected=[name])
    assert len(report.results) == 1
    assert report.results[0].name == name
    assert report.results[0].ops_per_sec > 0
