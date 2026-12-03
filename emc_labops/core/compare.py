"""Before / after comparison of two runs.

Points are aligned per (detector, polarization) trace by nearest frequency within
``tol = max(larger RBW of the pair, rel_tol * f)`` (default rel_tol = 0.1 %).
``delta_db = after - before`` (negative = improvement).
"""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from emc_labops.core.limits import LimitTable
from emc_labops.core.margin import DEFAULT_GUARD_BAND_DB, Evaluation, MarginEntry, evaluate
from emc_labops.core.types import Detector, Point

DEFAULT_REL_TOL = Decimal("0.001")
DEFAULT_PEAK_THRESHOLD_DB = Decimal("6")  # a "peak" = margin entry closer than this to the limit


@dataclass(frozen=True, slots=True)
class DeltaPoint:
    detector: Detector
    polarization: str
    before: Point
    after: Point

    @property
    def frequency_hz(self) -> Decimal:
        return self.after.frequency_hz

    @property
    def delta_db(self) -> Decimal:
        return self.after.level - self.before.level


@dataclass(frozen=True)
class Comparison:
    before: Evaluation
    after: Evaluation
    deltas: list[DeltaPoint]
    new_peaks: list[MarginEntry]
    disappeared_peaks: list[MarginEntry]

    @property
    def worst_margin_change_db(self) -> Decimal | None:
        b, a = self.before.min_margin_db, self.after.min_margin_db
        return None if a is None or b is None else a - b

    def summary(self) -> str:
        b, a = self.before.min_margin_rounded, self.after.min_margin_rounded
        return (
            f"Worst margin {_fmt(b)} dB -> {_fmt(a)} dB; "
            f"verdict {self.before.verdict} -> {self.after.verdict}; "
            f"{len(self.new_peaks)} new / {len(self.disappeared_peaks)} disappeared peak(s)"
        )


def _fmt(v: Decimal | None) -> str:
    return "n/a" if v is None else f"{v:+.2f}"


def _tol(a: Point, b: Point, rel_tol: Decimal, tol_hz: Decimal | None) -> Decimal:
    if tol_hz is not None:
        return tol_hz
    rbw = max(a.rbw_hz or Decimal(0), b.rbw_hz or Decimal(0))
    return max(rbw, max(a.frequency_hz, b.frequency_hz) * rel_tol)


def align(
    before: Sequence[Point],
    after: Sequence[Point],
    *,
    rel_tol: Decimal = DEFAULT_REL_TOL,
    tol_hz: Decimal | None = None,
) -> list[DeltaPoint]:
    """Nearest-frequency match of each *after* point in the same trace of *before*."""
    by_trace: dict[tuple[Detector, str], list[Point]] = defaultdict(list)
    for p in before:
        by_trace[p.trace_key].append(p)
    freqs: dict[tuple[Detector, str], list[Decimal]] = {}
    for k, v in by_trace.items():
        v.sort(key=lambda p: p.frequency_hz)
        freqs[k] = [p.frequency_hz for p in v]
    out: list[DeltaPoint] = []
    for a in after:
        k = a.trace_key
        if k not in by_trace:
            continue
        fs = freqs[k]
        i = bisect_left(fs, a.frequency_hz)
        best: Point | None = None
        for j in (i - 1, i):
            if 0 <= j < len(fs):
                cand = by_trace[k][j]
                if best is None or abs(cand.frequency_hz - a.frequency_hz) < abs(
                    best.frequency_hz - a.frequency_hz
                ):
                    best = cand
        if best is not None and abs(best.frequency_hz - a.frequency_hz) <= _tol(
            best, a, rel_tol, tol_hz
        ):
            out.append(DeltaPoint(a.detector, a.polarization, best, a))
    out.sort(key=lambda d: (d.detector, d.polarization, d.frequency_hz))
    return out


def _significant(ev: Evaluation, threshold_db: Decimal) -> list[MarginEntry]:
    return [e for e in ev.worst if e.margin_db < threshold_db]


def _unmatched(
    xs: Sequence[MarginEntry], ys: Sequence[MarginEntry], rel_tol: Decimal
) -> list[MarginEntry]:
    out = []
    for x in xs:
        tol = max(x.point.rbw_hz or Decimal(0), x.frequency_hz * rel_tol)
        if not any(abs(x.frequency_hz - y.frequency_hz) <= tol for y in ys):
            out.append(x)
    return out


def compare_runs(
    before: Sequence[Point],
    after: Sequence[Point],
    table: LimitTable,
    *,
    guard_band_db: Decimal = DEFAULT_GUARD_BAND_DB,
    rel_tol: Decimal = DEFAULT_REL_TOL,
    tol_hz: Decimal | None = None,
    peak_threshold_db: Decimal = DEFAULT_PEAK_THRESHOLD_DB,
    top_n: int = 20,
) -> Comparison:
    ev_b = evaluate(before, table, guard_band_db=guard_band_db, top_n=top_n)
    ev_a = evaluate(after, table, guard_band_db=guard_band_db, top_n=top_n)
    peaks_b = _significant(ev_b, peak_threshold_db)
    peaks_a = _significant(ev_a, peak_threshold_db)
    # peak matching uses a wider window than point alignment (peaks shift between scans)
    peak_rel = max(rel_tol, Decimal("0.005"))
    return Comparison(
        before=ev_b,
        after=ev_a,
        deltas=align(before, after, rel_tol=rel_tol, tol_hz=tol_hz),
        new_peaks=_unmatched(peaks_a, peaks_b, peak_rel),
        disappeared_peaks=_unmatched(peaks_b, peaks_a, peak_rel),
    )
