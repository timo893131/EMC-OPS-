"""Command-line interface: ``emc-labops <command>``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from emc_labops.core.limits import load_limit_table


def cmd_validate_limits(args: argparse.Namespace) -> int:
    paths = (
        sorted(Path(args.path).glob("*.yaml")) if Path(args.path).is_dir() else [Path(args.path)]
    )
    bad = 0
    for p in paths:
        try:
            t = load_limit_table(p)
        except (ValidationError, OSError) as exc:
            bad += 1
            print(f"FAIL {p}: {exc}", file=sys.stderr)
            continue
        print(f"OK   {p.name:32} {t.name} ({len(t.segments)} segments)")
    if not paths:
        print(f"no limit files in {args.path}", file=sys.stderr)
        return 1
    return 1 if bad else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="emc-labops", description="EMC LabOps command line")
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate-limits", help="validate limit-table YAML files")
    v.add_argument("path", nargs="?", default="limits")
    v.set_defaults(func=cmd_validate_limits)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
