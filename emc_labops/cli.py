"""Command-line interface: ``emc-labops <command>``."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from emc_labops import __version__
from emc_labops.config import Settings, load_settings
from emc_labops.core.compare import compare_runs
from emc_labops.core.harmonics import find_harmonic_sources
from emc_labops.core.limits import LimitTable, load_limit_dir, load_limit_table, select_table
from emc_labops.core.margin import Evaluation, MarginEntry, evaluate
from emc_labops.core.meta import RunMeta, load_meta
from emc_labops.core.types import round_db, to_decimal
from emc_labops.importers import ImportResult, ImportValidationError, import_file

MHZ = Decimal(1_000_000)


@dataclass
class LoadedRun:
    result: ImportResult
    meta: RunMeta | None
    table: LimitTable


def _meta_path(scan: Path, explicit: str | None) -> Path | None:
    if explicit:
        return Path(explicit)
    cand = scan.with_suffix(".yaml")
    return cand if cand.exists() else None


def load_run(scan: str, *, meta: str | None, limits: str | None, settings: Settings) -> LoadedRun:
    path = Path(scan)
    result = import_file(path)
    mp = _meta_path(path, meta)
    run_meta = load_meta(mp) if mp else None
    if limits:
        table = load_limit_table(limits)
    elif run_meta:
        table = select_table(
            load_limit_dir(settings.limits_dir).values(),
            standard=run_meta.standard,
            limit_class=run_meta.limit_class,
            test_type=run_meta.test_type,
            distance_m=run_meta.distance_m,
        )
    else:
        raise LookupError(f"no metadata YAML next to {path}; pass --meta or --limits")
    return LoadedRun(result, run_meta, table)


def _entry_dict(e: MarginEntry) -> dict[str, object]:
    return {
        "frequency_hz": str(e.frequency_hz),
        "detector": e.point.detector.value,
        "polarization": e.point.polarization,
        "level": str(e.point.level),
        "limit_detector": e.limit_detector.value,
        "limit": str(round_db(e.limit_db)),
        "margin_db": str(e.margin_rounded),
        "kind": e.kind.value,
    }


def _eval_dict(ev: Evaluation) -> dict[str, object]:
    return {
        "verdict": ev.verdict.value,
        "guard_band_db": str(ev.guard_band_db),
        "min_margin_db": None if ev.min_margin_rounded is None else str(ev.min_margin_rounded),
        "worst": [_entry_dict(e) for e in ev.worst],
        "failures": len(ev.failures),
        "needs_final_measurement": [_entry_dict(e) for e in ev.needs_final],
    }


def _print_entries(entries: Sequence[MarginEntry]) -> None:
    print(
        f"  {'#':>2} {'freq (MHz)':>12} {'det':>4} {'pol':>3} {'level':>8} "
        f"{'limit':>8} {'margin':>8}  note"
    )
    for i, e in enumerate(entries, 1):
        note = f"PK vs {e.limit_detector} limit, no final" if e.kind == "pk_screen" else ""
        print(
            f"  {i:>2} {e.frequency_hz / MHZ:>12.4f} {e.point.detector:>4} "
            f"{e.point.polarization or '-':>3} {e.point.level:>8.2f} {round_db(e.limit_db):>8.2f} "
            f"{e.margin_rounded:>+8.2f}  {note}"
        )


def cmd_analyze(args: argparse.Namespace) -> int:
    settings = load_settings()
    gb = to_decimal(args.guard_band) if args.guard_band is not None else settings.guard_band_db
    run = load_run(args.scan, meta=args.meta, limits=args.limits, settings=settings)
    t0 = time.perf_counter()
    ev = evaluate(run.result.points, run.table, guard_band_db=gb, top_n=args.top)
    elapsed = time.perf_counter() - t0
    if args.json:
        out = {
            "run_id": run.meta.run_id if run.meta else None,
            "file": run.result.filename,
            "sha256": run.result.sha256,
            "importer": run.result.importer,
            "points": len(run.result.points),
            "limit_table": run.table.name,
            "tool_version": __version__,
            **_eval_dict(ev),
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        rid = run.meta.run_id if run.meta else run.result.filename
        print(f"Run {rid}: {len(run.result.points)} points, limits: {run.table.name}")
        print(
            f"  sha256 {run.result.sha256[:16]}..  importer {run.result.importer}  "
            f"analysis {elapsed * 1000:.0f} ms"
        )
        print(
            f"Verdict: {ev.verdict}  (min margin {_fmt(ev.min_margin_rounded)} dB, "
            f"guard band {gb} dB)"
        )
        print(f"Worst {len(ev.worst)} points:")
        _print_entries(ev.worst)
        if ev.needs_final:
            print(
                f"{len(ev.needs_final)} PK peak(s) exceed a QP/AV limit without a final reading "
                "-> QP/AV re-measurement needed."
            )
    return 0


def _fmt(v: Decimal | None) -> str:
    return "n/a" if v is None else f"{v:+.2f}"


def cmd_compare(args: argparse.Namespace) -> int:
    settings = load_settings()
    before = load_run(args.before, meta=None, limits=args.limits, settings=settings)
    after = load_run(args.after, meta=None, limits=args.limits, settings=settings)
    cmp = compare_runs(
        before.result.points, after.result.points, after.table, guard_band_db=settings.guard_band_db
    )
    if args.json:
        print(
            json.dumps(
                {
                    "before": _eval_dict(cmp.before),
                    "after": _eval_dict(cmp.after),
                    "worst_margin_change_db": None
                    if cmp.worst_margin_change_db is None
                    else str(round_db(cmp.worst_margin_change_db)),
                    "aligned_points": len(cmp.deltas),
                    "new_peaks": [_entry_dict(e) for e in cmp.new_peaks],
                    "disappeared_peaks": [_entry_dict(e) for e in cmp.disappeared_peaks],
                    "summary": cmp.summary(),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(cmp.summary())
        print(f"Aligned points: {len(cmp.deltas)}")
        print("Worst after:")
        _print_entries(cmp.after.worst)
    return 0


def cmd_harmonics(args: argparse.Namespace) -> int:
    settings = load_settings()
    f = to_decimal(args.freq_mhz) * MHZ
    cands = find_harmonic_sources(
        f, settings.clocks, rbw_hz=args.rbw, max_order=settings.harmonic_max_order
    )
    print(f"Harmonic source candidates for {args.freq_mhz} MHz (speculative / 推測):")
    if not cands:
        print("  none within tolerance")
    for c in cands:
        print(f"  {c.describe()}")
    return 0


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


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from emc_labops.api.app import create_app

    uvicorn.run(
        create_app(demo_dir=Path(args.demo_dir)),
        host=args.host,
        port=args.port,
        log_level="warning",
    )
    return 0


def cmd_seed_demo(args: argparse.Namespace) -> int:
    from emc_labops.services import LabOps

    ops = LabOps(load_settings())
    ops.init()
    n = ops.seed_demo(Path(args.demo_dir))
    print(f"imported {n} demo run(s) into {ops.settings.database_url}")
    return 0


def cmd_demo_data(args: argparse.Namespace) -> int:
    from emc_labops import demo

    runs = demo.generate(Path(args.out))
    print(f"wrote {len(runs)} runs to {args.out}")
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    from emc_labops.services import LabOps

    ops = LabOps(load_settings())
    ops.init(Path(args.demo_dir))
    a = ops.ask(args.question, top_k=args.top)
    if args.json:
        from dataclasses import asdict

        print(json.dumps(asdict(a), ensure_ascii=False, indent=2))
        return 0
    print(a.answer)
    for c in a.citations:
        print(f"  [{c.n}] {c.source}" + (f" § {c.section}" if c.section else "") + f" — {c.title}")
    print(f"(retrieval: {a.mode}, answer: {a.generator})", file=sys.stderr)
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    import os

    if args.root:
        os.chdir(args.root)  # config.yaml, limits/, knowledge/ and data/ are relative paths
    from emc_labops import mcp_server

    mcp_server.main(Path(args.demo_dir))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="emc-labops", description="EMC LabOps command line")
    sub = ap.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate-limits", help="validate limit-table YAML files")
    v.add_argument("path", nargs="?", default="limits")
    v.set_defaults(func=cmd_validate_limits)

    a = sub.add_parser("analyze", help="margin, verdict and worst points of one scan")
    a.add_argument("scan", help="scan file (CSV or simulated instrument export)")
    a.add_argument("--meta", help="metadata YAML (default: <scan>.yaml)")
    a.add_argument("--limits", help="limit table YAML (default: chosen from metadata)")
    a.add_argument("--guard-band", type=str, default=None, help="dB, default from config")
    a.add_argument("--top", type=int, default=10)
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_analyze)

    c = sub.add_parser("compare", help="before/after comparison of two scans")
    c.add_argument("before")
    c.add_argument("after")
    c.add_argument("--limits")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_compare)

    h = sub.add_parser("harmonics", help="which configured clock could produce a frequency")
    h.add_argument("freq_mhz")
    h.add_argument("--rbw", type=float, default=120e3, help="RBW in Hz (default 120 kHz)")
    h.set_defaults(func=cmd_harmonics)

    sv = sub.add_parser("serve", help="run the web service")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--demo-dir", default="data/demo")
    sv.set_defaults(func=cmd_serve)

    sd = sub.add_parser("seed-demo", help="migrate the DB and import the synthetic demo data")
    sd.add_argument("--demo-dir", default="data/demo")
    sd.set_defaults(func=cmd_seed_demo)

    dd = sub.add_parser("demo-data", help="generate synthetic demo data files")
    dd.add_argument("--out", default="data/demo")
    dd.set_defaults(func=cmd_demo_data)

    q = sub.add_parser("ask", help="answer a question from notes and cases, with citations")
    q.add_argument("question")
    q.add_argument("--top", type=int, default=3)
    q.add_argument("--demo-dir", default="data/demo")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_ask)

    m = sub.add_parser("mcp", help="run the read-only MCP server on stdio")
    m.add_argument("--root", help="project directory (config.yaml, limits/, knowledge/)")
    m.add_argument("--demo-dir", default="data/demo", help="used only with SEED_DEMO=true")
    m.set_defaults(func=cmd_mcp)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except ImportValidationError as exc:
        print("Import failed:", file=sys.stderr)
        for e in exc.errors:
            print(f"  {e}", file=sys.stderr)
        return 2
    except (LookupError, ValidationError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
