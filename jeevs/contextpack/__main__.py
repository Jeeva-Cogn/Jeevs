"""Pack a repository into an LLM-ready context bundle.

    python -m jeevs.contextpack .                       # print the bundle
    python -m jeevs.contextpack . -o bundle.md          # write it
    python -m jeevs.contextpack . --budget 50000 --json # JSON manifest
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jeevs.contextpack.packer import PackOptions, pack_repository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jeevs.contextpack")
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("-o", "--output", type=Path, default=None)
    parser.add_argument("--budget", type=int, default=100_000,
                        help="approximate token budget (default 100000)")
    parser.add_argument("--include", nargs="*", default=["*"])
    parser.add_argument("--exclude", nargs="*", default=[])
    parser.add_argument("--no-redact", action="store_true")
    parser.add_argument("--json", action="store_true",
                        help="emit the JSON manifest instead of the text bundle")
    args = parser.parse_args(argv)

    options = PackOptions(
        include=tuple(args.include), exclude=tuple(args.exclude),
        token_budget=args.budget, redact_secrets=not args.no_redact)
    bundle = pack_repository(args.root, options)

    if args.json:
        import json
        rendered = json.dumps(bundle.as_dict(), indent=2, sort_keys=True) + "\n"
    else:
        rendered = bundle.render()

    if args.output is not None:
        args.output.write_text(rendered, encoding="utf-8")
        print(f"packed {len(bundle.files)} files "
              f"(~{bundle.total_tokens} tokens) -> {args.output}"
              + ("  [truncated]" if bundle.truncated else ""))
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
