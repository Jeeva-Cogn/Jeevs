"""Run the platform audit — Prime inspects Jeevs.

    python -m jeevs.validation.audit_main            # print the audit JSON
    python -m jeevs.validation.audit_main -o dir/     # also write platform-audit.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jeevs.validation.audit import run_platform_audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.validation.audit_main")
    parser.add_argument("-o", "--output", type=Path, default=None)
    args = parser.parse_args(argv)

    report = run_platform_audit()
    print(report.to_json())
    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "platform-audit.json").write_text(
            report.to_json() + "\n", encoding="utf-8")
    # Exit non-zero only on a genuine operational risk (never on
    # requires_credentials, which is an honest environment fact, not a failure).
    risks = report.by_category().get("operational_risk", [])
    return 1 if risks else 0


if __name__ == "__main__":
    sys.exit(main())
