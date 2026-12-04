"""Benchmark: import + analysis of a ~10k-point RE scan.

Usage: python scripts/bench.py [--repeat 5] [--file data/demo/runs/AUR-EVT-RE.csv]
Generates demo data first if the file is missing. Prints median timings:

- core: parse the file + margin/verdict evaluation (pure functions, no DB)
- service: the full upload path, ``LabOps.import_run`` into a fresh SQLite DB
  (parse, store 10k points, analyse, store the summary); DB creation and
  migrations are excluded from the timing.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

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
        from emc_labops import demo as generate_demo_data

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
    t_svc = _service_import(args.file, args.repeat)
    out = {
        "file": args.file.name,
        "points": n,
        "repeat": args.repeat,
        "import_s_median": round(statistics.median(t_imp), 3),
        "analysis_s_median": round(statistics.median(t_ana), 3),
        "total_s_median": round(
            statistics.median(a + b for a, b in zip(t_imp, t_ana, strict=True)), 3
        ),
        "service_import_and_analysis_s_median": round(statistics.median(t_svc), 3),
        "python": platform.python_version(),
        "cpu": _cpu(),
        "cpus": os.cpu_count(),
        "machine": platform.machine(),
    }
    print(json.dumps(out, indent=2))


def _service_import(scan: Path, repeat: int) -> list[float]:
    from emc_labops.config import load_settings
    from emc_labops.services import LabOps

    meta = load_meta(scan.with_suffix(".yaml"))
    data = scan.read_bytes()
    times = []
    for _ in range(repeat):
        with tempfile.TemporaryDirectory() as tmp:
            settings = load_settings(ROOT / "config.yaml").model_copy(
                update={
                    "database_url": f"sqlite:///{Path(tmp) / 'bench.db'}",
                    "limits_dir": ROOT / "limits",
                    "seed_demo": False,
                }
            )
            ops = LabOps(settings)
            ops.init()
            t0 = time.perf_counter()
            ops.import_run(meta, scan.name, data)
            times.append(time.perf_counter() - t0)
            ops.db.engine.dispose()
    return times


def _cpu() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


if __name__ == "__main__":
    main()
