"""Generate the complete v1.0 release package.

    python -m jeevs.certification.release_main -o release/

Runs every certification, assembles the release candidate, writes the full
package (RC report, per-section JSON, SBOM, human-readable summary), and exits
non-zero on a NO-GO decision.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jeevs.certification.release import assemble, render_summary, write_release_package


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.certification.release_main")
    parser.add_argument("-o", "--output", type=Path, default=Path("release"))
    parser.add_argument("--benchmark-scale", type=int, default=20)
    parser.add_argument("--no-benchmarks", action="store_true")
    parser.add_argument("--no-chaos", action="store_true")
    args = parser.parse_args(argv)

    rc = assemble(benchmark_scale=args.benchmark_scale,
                  include_chaos=not args.no_chaos,
                  include_benchmarks=not args.no_benchmarks)
    print(render_summary(rc))
    written = write_release_package(args.output, rc)
    print(f"wrote {len(written)} release artifacts to {args.output}")
    return 0 if rc.go else 1


if __name__ == "__main__":
    sys.exit(main())
