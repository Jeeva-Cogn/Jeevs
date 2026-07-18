"""The benchmark laboratory — reproducible performance measurement.

Every result is measured on the running machine; nothing is fabricated. The
harness (:mod:`.harness`) provides warm-up/measured timing with a full
latency distribution and captured environment; the suite (:mod:`.suite`)
applies it to real subsystem operations — persistence, queue, memory,
scheduler, cron, hashing, events, and platform startup.

    python -m jeevs.benchmarks --scale 200 -o benchmarks/

Absolute latencies are machine-dependent; what is reproducible is the
methodology and the relative shape of the results.
"""

from jeevs.benchmarks.harness import (
    BenchmarkReport,
    BenchmarkResult,
    environment,
    measure,
    measure_async,
    run,
)
from jeevs.benchmarks.suite import (
    benchmark_names,
    run_benchmarks,
    run_benchmarks_async,
)

__all__ = [
    "BenchmarkReport",
    "BenchmarkResult",
    "benchmark_names",
    "environment",
    "measure",
    "measure_async",
    "run",
    "run_benchmarks",
    "run_benchmarks_async",
]
