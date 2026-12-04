"""Generate synthetic, reproducible EMC demo data.

Everything produced here is *synthetic*: fictional products, fictional boards,
spectra built from a simple physical-ish model:

* noise floor (rising with frequency for RE, falling for CE)
* clock harmonic combs with optional spread-spectrum (SSC) widening
* DC-DC switching harmonics (CE low band)
* a few random spurs

Output (default ``data/demo``)::

    runs/<run_id>.csv   standard CSV (see emc_labops/importers/standard_csv.py)
    runs/<run_id>.yaml  run metadata
    runs/<run_id>.dat   (one run only) the same data in the simulated instrument format
    cases.yaml          demo debugging cases

Usage: python scripts/generate_demo_data.py [--out data/demo] [--seed 20261203]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

DEFAULT_SEED = 20261203

# ---------------------------------------------------------------------------
# Scenario model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Emitter:
    name: str
    f0_hz: float
    level_db: float  # PK level of the fundamental, in the trace unit, RBW-normalised
    slope_db_per_decade: float = 20.0
    odd_boost_db: float = 4.0
    ssc_ppm: float = 0.0
    f_max_hz: float = 6e9
    pol_bias_db: float = 2.0  # + on H, - on V (RE only)
    broadband: bool = False  # QP/AV notably below PK (switching noise, SSC)


@dataclass(frozen=True)
class Product:
    code: str
    name: str
    standard: str
    limit_class: str
    distance_m: int
    re_emitters: tuple[Emitter, ...]
    ce_emitters: tuple[Emitter, ...]
    rework: Rework
    re_offset_db: float = 0.0  # global level trim so the demo shows a mix of verdicts
    ce_offset_db: float = 0.0


@dataclass(frozen=True)
class Rework:
    test_type: str
    emitter: str
    attenuation_db: float
    note: str


BUILDS = (
    ("EVT", dt.date(2026, 9, 15), 0.0),
    ("DVT", dt.date(2026, 10, 20), -3.5),
    ("PVT", dt.date(2026, 11, 24), -6.5),
)
MAX_FINALS = 12
# One run is a prescan whose final measurements are still pending -> demonstrates NEEDS_QP.
MAX_FINALS_OVERRIDE = {"AUR-DVT-RE": 0}

PRODUCTS = (
    Product(
        code="AUR",
        name="Aurora-S1 Mini PC",
        standard="CISPR 32",
        limit_class="B",
        distance_m=3,
        re_emitters=(
            Emitter("USB2 PLL ref", 48e6, 49.0, 16, 5, f_max_hz=1.2e9),
            Emitter("Ethernet PHY", 25e6, 40.0, 18, 4, f_max_hz=1e9),
            Emitter("CPU BCLK", 100e6, 50.0, 12, 3, ssc_ppm=5000, f_max_hz=3e9, broadband=True),
            Emitter("DDR4 clock", 1.2e9, 58.0, 10, 2, f_max_hz=6e9),
        ),
        ce_emitters=(
            Emitter("DC-DC VCORE switching", 400e3, 66.0, 22, 3, f_max_hz=30e6, broadband=True),
            Emitter("PSU PFC switching", 65e3, 70.0, 22, 2, f_max_hz=5e6, broadband=True),
        ),
        rework=Rework(
            "RE",
            "USB2 PLL ref",
            6.0,
            "Rework: ferrite bead + 0402 shunt cap on USB2 PLL reference trace",
        ),
        re_offset_db=-12.0,
        ce_offset_db=-10.5,
    ),
    Product(
        code="BOR",
        name="Borealis-M2 Server Node",
        standard="FCC Part 15",
        limit_class="B",
        distance_m=3,
        re_emitters=(
            Emitter("CPU BCLK", 100e6, 55.0, 12, 3, ssc_ppm=0, f_max_hz=3e9),
            Emitter("Audio codec MCLK", 24.576e6, 36.0, 20, 4, f_max_hz=600e6),
            Emitter("eMMC/SD clock", 200e6, 46.0, 14, 3, f_max_hz=2e9),
        ),
        ce_emitters=(
            Emitter("DC-DC VCORE switching", 400e3, 62.0, 20, 3, f_max_hz=30e6, broadband=True),
        ),
        rework=Rework(
            "RE",
            "CPU BCLK",
            6.0,
            "Rework: enable BCLK spread-spectrum and add chassis gasket at rear I/O",
        ),
        re_offset_db=-10.0,
        ce_offset_db=-7.0,
    ),
    Product(
        code="CIR",
        name="Cirrus-T3 Thin Client",
        standard="CISPR 32",
        limit_class="B",
        distance_m=3,
        re_emitters=(
            Emitter("Ethernet PHY", 25e6, 42.0, 18, 5, f_max_hz=1e9),
            Emitter("PCIe REFCLK", 100e6, 44.0, 14, 3, f_max_hz=3e9),
        ),
        ce_emitters=(
            Emitter("DC-DC VCORE switching", 400e3, 71.0, 20, 4, f_max_hz=30e6, broadband=True),
            Emitter("PSU PFC switching", 65e3, 68.0, 22, 2, f_max_hz=5e6, broadband=True),
        ),
        rework=Rework(
            "CE",
            "DC-DC VCORE switching",
            6.0,
            "Rework: RC snubber on VCORE switch node + larger input X-cap",
        ),
        re_offset_db=-6.0,
        ce_offset_db=-15.0,
    ),
)

# ---------------------------------------------------------------------------
# Spectrum synthesis
# ---------------------------------------------------------------------------


@dataclass
class Band:
    freqs: np.ndarray
    rbw_hz: float


def _seed(*parts: object) -> int:
    return zlib.crc32("|".join(map(str, parts)).encode())


def _re_bands() -> list[Band]:
    return [
        Band(np.linspace(30e6, 1e9, 4001), 120e3),
        Band(np.linspace(1.005e9, 6e9, 1000), 1e6),
    ]


def _ce_bands() -> list[Band]:
    return [Band(np.geomspace(150e3, 30e6, 2001), 9e3)]


def _floor(test_type: str, f: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    if test_type == "RE":
        base = np.where(f < 1e9, 18 + 6 * np.log10(f / 30e6), 36 + 4 * np.log10(f / 1e9))
    else:
        base = 38 - 9 * np.log10(f / 150e3)
    return base + rng.normal(0, 1.2, f.size)


def _harmonic_levels(
    e: Emitter, build_delta: float, rng: np.random.Generator
) -> list[tuple[int, float]]:
    out = []
    n_max = int(e.f_max_hz // e.f0_hz)
    for n in range(1, n_max + 1):
        lvl = e.level_db + build_delta - e.slope_db_per_decade * np.log10(n)
        lvl += e.odd_boost_db if n % 2 else 0.0
        lvl += rng.normal(0, 2.0)
        out.append((n, float(lvl)))
    return out


def _add_comb(
    power: np.ndarray,
    band: Band,
    e: Emitter,
    levels: list[tuple[int, float]],
    pol_sign: float,
    attenuation: float,
) -> None:
    f = band.freqs
    step = float(np.median(np.diff(f)))
    for n, lvl in levels:
        fn = n * e.f0_hz
        if fn < f[0] - 5 * step or fn > f[-1] + 5 * step:
            continue
        spread = fn * e.ssc_ppm * 1e-6
        width = max(band.rbw_hz, spread)
        center = fn - spread / 2  # down-spread
        peak = lvl - 10 * np.log10(width / band.rbw_hz) + pol_sign * e.pol_bias_db - attenuation
        sigma = max(width / 2.355, step * 0.6)
        lo, hi = np.searchsorted(f, [center - 6 * sigma, center + 6 * sigma])
        if hi <= lo:
            continue
        seg = f[lo:hi]
        power[lo:hi] += 10 ** (peak / 10) * np.exp(-0.5 * ((seg - center) / sigma) ** 2)


@dataclass
class Trace:
    detector: str
    polarization: str
    band_rbw: list[float]
    freqs: np.ndarray
    levels: np.ndarray
    rbw: np.ndarray
    height: list[float | None] = field(default_factory=list)
    azimuth: list[float | None] = field(default_factory=list)


def _limit_lookup(product: Product, test_type: str):
    """Tiny limit lookup for picking final-measurement frequencies (not the core)."""
    from emc_labops.core.limits import load_limit_dir, select_table
    from emc_labops.core.types import Detector

    limits_dir = Path(os.environ.get("EMC_LABOPS_LIMITS_DIR", "limits"))
    if not limits_dir.is_dir():
        limits_dir = Path(__file__).resolve().parents[1] / "limits"
    tables = load_limit_dir(limits_dir).values()
    table = select_table(
        tables,
        standard=product.standard,
        limit_class=product.limit_class,
        test_type=test_type,
        distance_m=product.distance_m,
    )

    def lim(f: float, det: str) -> float | None:
        v = table.limit_at(round(f), Detector(det))
        return None if v is None else float(v)

    return lim


def synthesize(
    product: Product,
    test_type: str,
    build_delta: float,
    run_id: str,
    struct_seed: int,
    attenuation: dict[str, float],
) -> list[dict[str, object]]:
    rng_struct = np.random.default_rng(struct_seed)
    rng_noise = np.random.default_rng(_seed(run_id, struct_seed))
    emitters = product.re_emitters if test_type == "RE" else product.ce_emitters
    bands = _re_bands() if test_type == "RE" else _ce_bands()
    pols = ("H", "V") if test_type == "RE" else ("L1", "N")
    unit = "dBuV/m" if test_type == "RE" else "dBuV"
    offset = product.re_offset_db if test_type == "RE" else product.ce_offset_db
    harm = {e.name: _harmonic_levels(e, build_delta + offset, rng_struct) for e in emitters}
    spurs = [
        (
            float(rng_struct.uniform(bands[0].freqs[0], bands[-1].freqs[-1])),
            float(rng_struct.uniform(-14, -6)),
        )
        for _ in range(4)
    ]
    lim = _limit_lookup(product, test_type)

    rows: list[dict[str, object]] = []
    finals: list[dict[str, object]] = []
    for pol_i, pol in enumerate(pols):
        pol_sign = 1.0 if pol_i == 0 else -1.0
        for band in bands:
            f = band.freqs
            power = 10 ** (_floor(test_type, f, rng_noise) / 10)
            for e in emitters:
                _add_comb(
                    power,
                    band,
                    e,
                    harm[e.name],
                    pol_sign if test_type == "RE" else 0.3 * pol_sign,
                    attenuation.get(e.name, 0.0),
                )
            for sf, rel in spurs:
                if f[0] <= sf <= f[-1]:
                    lvl0 = lim(sf, "QP") or lim(sf, "AV") or 40.0
                    i = int(np.searchsorted(f, sf))
                    power[min(i, f.size - 1)] += 10 ** ((lvl0 + rel) / 10)
            level = 10 * np.log10(power)
            for fi, li in zip(f, level, strict=True):
                rows.append(
                    {
                        "frequency_hz": int(round(fi)),
                        "level": round(float(li), 2),
                        "unit": unit,
                        "detector": "PK",
                        "polarization": pol,
                        "height_cm": "",
                        "azimuth_deg": "",
                        "rbw_hz": int(band.rbw_hz),
                    }
                )
            finals.extend(
                _finals(test_type, f, level, band.rbw_hz, pol, unit, lim, emitters, rng_noise)
            )
    # final measurements: keep the worst MAX_FINALS per detector, sorted per trace
    out = rows
    for det in ("QP", "AV"):
        cand = [r for r in finals if r["detector"] == det]
        cand.sort(key=lambda r: r["_excess"], reverse=True)
        spaced: list[dict[str, object]] = []
        for r in cand:  # one final per peak region (0.5 % of f) and polarization
            f_r = float(r["frequency_hz"])  # type: ignore[arg-type]
            if all(
                r["polarization"] != k["polarization"]
                or abs(f_r - float(k["frequency_hz"])) > 0.005 * f_r  # type: ignore[arg-type]
                for k in spaced
            ):
                spaced.append(r)
        cand = spaced
        keep = cand[: MAX_FINALS_OVERRIDE.get(run_id.removesuffix("-R1"), MAX_FINALS)]
        keep.sort(key=lambda r: (r["polarization"], r["frequency_hz"]))
        for r in keep:
            r.pop("_excess")
        out = out + keep
    return out


def _finals(test_type, f, level, rbw, pol, unit, lim, emitters, rng):
    """Pick local PK maxima close to the QP/AV limit and simulate final readings."""
    res = []
    idx = [i for i in range(1, f.size - 1) if level[i] >= level[i - 1] and level[i] >= level[i + 1]]
    for det in ("QP", "AV"):
        for i in idx:
            L = lim(float(f[i]), det)
            if L is None:
                continue
            excess = float(level[i]) - L
            if excess < -6:
                continue
            bb = _is_broadband(float(f[i]), emitters)
            if det == "QP":
                drop = rng.uniform(2.0, 3.0) if bb else rng.uniform(0.3, 0.8)
            else:
                drop = rng.uniform(7.0, 9.0) if bb else rng.uniform(1.0, 2.0)
            res.append(
                {
                    "frequency_hz": int(round(f[i])),
                    "level": round(float(level[i]) - drop, 2),
                    "unit": unit,
                    "detector": det,
                    "polarization": pol,
                    "height_cm": int(rng.integers(100, 401)) if test_type == "RE" else "",
                    "azimuth_deg": int(rng.integers(0, 360)) if test_type == "RE" else "",
                    "rbw_hz": int(rbw),
                    "_excess": excess,
                }
            )
    return res


def _is_broadband(fi: float, emitters) -> bool:
    for e in emitters:
        if not e.broadband:
            continue
        n = round(fi / e.f0_hz)
        if n >= 1 and abs(fi - n * e.f0_hz) <= max(2e5, n * e.f0_hz * 0.006):
            return True
    return False


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

CSV_COLUMNS = [
    "frequency_hz",
    "level",
    "unit",
    "detector",
    "polarization",
    "height_cm",
    "azimuth_deg",
    "rbw_hz",
]


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    order = {"PK": 0, "QP": 1, "AV": 2}
    rows = sorted(
        rows,
        key=lambda r: (order[str(r["detector"])], str(r["polarization"]), int(r["frequency_hz"])),
    )  # type: ignore[call-overload]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _write_sim(path: Path, rows: list[dict[str, object]], unit: str) -> None:
    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for r in rows:
        groups.setdefault((str(r["detector"]), str(r["polarization"])), []).append(r)
    lines = ["Type;SIM-EMI-RX;", "Version;1.0;", f"Unit;{unit};"]
    for t, ((det, pol), grp) in enumerate(sorted(groups.items()), start=1):
        grp.sort(key=lambda r: int(r["frequency_hz"]))  # type: ignore[call-overload]
        lines += [
            f"Trace;{t};",
            f"Detector;{det};",
            f"Polarization;{pol};",
            f"RBW;{grp[0]['rbw_hz']};Hz",
            f"Values;{len(grp)};",
        ]
        lines += [f"{r['frequency_hz']};{r['level']:.2f};" for r in grp]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_meta(path: Path, meta: dict[str, object]) -> None:
    path.write_text(yaml.safe_dump(meta, sort_keys=False, allow_unicode=True), encoding="utf-8")


def generate(out: Path, seed: int = DEFAULT_SEED) -> list[str]:
    runs_dir = out / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for prod in PRODUCTS:
        for build, date, delta in BUILDS:
            for tt in ("RE", "CE"):
                run_id = f"{prod.code}-{build}-{tt}"
                struct_seed = _seed(seed, prod.code, tt)  # same board layout across builds
                rows = synthesize(prod, tt, delta, run_id, struct_seed, {})
                _write_csv(runs_dir / f"{run_id}.csv", rows)
                note = f"Synthetic {build} {tt} scan"
                if MAX_FINALS_OVERRIDE.get(run_id) == 0:
                    note += " (prescan only; QP/AV final measurements pending)"
                meta = _meta(prod, run_id, build, tt, date, note)
                _write_meta(runs_dir / f"{run_id}.yaml", meta)
                written.append(run_id)
                if build == "EVT" and tt == prod.rework.test_type:
                    rw_id = f"{run_id}-R1"
                    rw_rows = synthesize(
                        prod,
                        tt,
                        delta,
                        rw_id,
                        struct_seed,
                        {prod.rework.emitter: prod.rework.attenuation_db},
                    )
                    _write_csv(runs_dir / f"{rw_id}.csv", rw_rows)
                    rw_meta = _meta(
                        prod, rw_id, build, tt, date + dt.timedelta(days=3), prod.rework.note
                    )
                    rw_meta["parent_run_id"] = run_id
                    _write_meta(runs_dir / f"{rw_id}.yaml", rw_meta)
                    written.append(rw_id)
                if prod.code == "AUR" and build == "DVT" and tt == "CE":
                    _write_sim(runs_dir / f"{run_id}-SIM.dat", rows, "dBuV")
    (out / "cases.yaml").write_text(
        yaml.safe_dump(DEMO_CASES, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    return written


def _meta(prod: Product, run_id: str, build: str, tt: str, date: dt.date, notes: str):
    return {
        "run_id": run_id,
        "product": prod.name,
        "build": build,
        "test_type": tt,
        "standard": prod.standard,
        "class": prod.limit_class,
        "distance_m": prod.distance_m if tt == "RE" else None,
        "date": date,
        "notes": f"[SYNTHETIC DEMO DATA] {notes}",
        "parent_run_id": None,
    }


# ---------------------------------------------------------------------------
# Demo cases (fictional, written for this project)
# ---------------------------------------------------------------------------

DEMO_CASES: list[dict[str, object]] = yaml.safe_load(
    (Path(__file__).with_name("demo_cases.yaml")).read_text(encoding="utf-8")
)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("data/demo"))
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args(argv)
    runs = generate(args.out, args.seed)
    print(f"wrote {len(runs)} runs and {len(DEMO_CASES)} cases to {args.out}")


if __name__ == "__main__":
    main()
