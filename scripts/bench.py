"""Benchmark: import + analysis of a ~10k-point RE scan.

Usage: python scripts/bench.py [--repeat 5] [--file data/demo/runs/AUR-EVT-RE.csv]
Generates demo data first if the file is missing. Prints median timings.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from emc_labops.core.limits import load_limit_dir, select_table  # noqa: E402
from emc_labops.core.margin import evaluate  # noqa: E402
from emc_labops.core.meta import load_meta  # noqa: E402
from emc_labops.importers import import_file  # noqa: E402


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, default=ROOT / "data/demo/runs/AUR-EVT-RE.csv")
    ap.add_argument("--repeat", type=int, default=5)
    args = ap.parse_args(argv)
    if not args.file.exists():
        import generate_demo_data

        generate_demo_data.generate(ROOT / "data/demo")
    meta = load_meta(args.file.with_suffix(".yaml"))
    table = select_table(
        load_limit_dir(ROOT / "limits").values(),
        standard=meta.standard,
        limit_class=meta.limit_class,
        test_type=meta.test_type,
        distance_m=meta.distance_m,
    )
    t_imp, t_ana, n = [], [], 0
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        res = import_file(args.file)
        t1 = time.perf_counter()
        evaluate(res.points, table)
        t2 = time.perf_counter()
        t_imp.append(t1 - t0)
        t_ana.append(t2 - t1)
        n = len(res.points)
    out = {
        "file": args.file.name,
        "points": n,
        "repeat": args.repeat,
        "import_s_median": round(statistics.median(t_imp), 3),
        "analysis_s_median": round(statistics.median(t_ana), 3),
        "total_s_median": round(
            statistics.median(a + b for a, b in zip(t_imp, t_ana, strict=True)), 3
        ),
        "python": platform.python_version(),
        "machine": platform.machine(),
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
