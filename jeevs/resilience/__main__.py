"""Run the chaos / resilience certification from the command line.

    python -m jeevs.resilience              # print the resilience report
    python -m jeevs.resilience -o dir/       # also write resilience.json

Exit code is 0 when every scenario recovered (or is honestly recorded as a
documented limitation with recovered=false — in which case exit is 1).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jeevs.resilience.chaos import run_chaos


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.resilience")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="directory to write resilience.json into")
    args = parser.parse_args(argv)

    report = run_chaos()
    print(report.to_json())
    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "resilience.json").write_text(
            report.to_json() + "\n", encoding="utf-8")
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
