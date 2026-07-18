"""Run the production-certification suite from the command line.

    python -m jeevs.certification              # print the report, exit non-zero on failure
    python -m jeevs.certification -o certs/     # also write per-report JSON files

Exit code is 0 when nothing failed (warnings are allowed), 1 otherwise, so
the command drops straight into CI.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jeevs.certification.suite import run_certification


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.certification")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="directory to write per-report JSON into")
    parser.add_argument("--select", nargs="*", default=None,
                        help="run only the named reports")
    args = parser.parse_args(argv)

    result = run_certification(args.select)
    print(result.to_json())

    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "certification.json").write_text(
            result.to_json() + "\n", encoding="utf-8")
        for report in result.reports:
            (args.output / f"{report.name}.json").write_text(
                report.to_json() + "\n", encoding="utf-8")

    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
