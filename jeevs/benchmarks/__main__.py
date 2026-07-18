"""Run the benchmark laboratory from the command line.

    python -m jeevs.benchmarks                 # print a JSON report
    python -m jeevs.benchmarks --scale 200      # more iterations per benchmark
    python -m jeevs.benchmarks -o benchmarks/   # also write benchmarks.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jeevs.benchmarks.suite import run_benchmarks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.benchmarks")
    parser.add_argument("--scale", type=int, default=100,
                        help="iterations per benchmark (default 100)")
    parser.add_argument("--select", nargs="*", default=None,
                        help="run only the named benchmarks")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="directory to write benchmarks.json into")
    args = parser.parse_args(argv)

    report = run_benchmarks(scale=args.scale, selected=args.select)
    print(report.to_json())
    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "benchmarks.json").write_text(
            report.to_json() + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
