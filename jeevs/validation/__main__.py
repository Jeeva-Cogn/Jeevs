"""Run validation deliveries through Prime and print an honest report.

    python -m jeevs.validation --level 1
    python -m jeevs.validation --spec todo-app

Without a model backend Prime runs the pipeline but cannot generate; the report
says so plainly and scores nothing it cannot measure.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from jeevs.validation.harness import run_delivery
from jeevs.validation.history import BenchmarkHistory
from jeevs.validation.improvement import generate_reports
from jeevs.validation.specs import spec_by_name, specs_for_level


async def _run(level: int, spec_name: str) -> int:
    from jeevs.platform import JeevsPlatform

    from jeevs.validation.specs import ProjectSpec
    specs: tuple[ProjectSpec, ...]
    if spec_name:
        spec = spec_by_name(spec_name)
        specs = (spec,) if spec else ()
    else:
        specs = specs_for_level(level)
    if not specs:
        print("no matching specs")
        return 1

    platform = JeevsPlatform()
    await platform.start()
    history = BenchmarkHistory()
    try:
        for spec in specs:
            record = await run_delivery(platform, spec)
            history.record(record)
            print(f"{record.spec:20s} state={record.state:10s} "
                  f"{record.execution_seconds:.3f}s")
    finally:
        await platform.stop()

    print(json.dumps(history.summary(), indent=2, sort_keys=True))
    reports = generate_reports(history.records)
    print("\nImprovement recommendations (advisory — operator approval required):")
    for kind, report in sorted(reports.items()):
        print(f"  [{kind}] {report.recommendations[0]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="jeevs.validation")
    parser.add_argument("--level", type=int, default=1, choices=[1, 2, 3])
    parser.add_argument("--spec", default="")
    args = parser.parse_args()
    return asyncio.run(_run(args.level, args.spec))


if __name__ == "__main__":
    sys.exit(main())
