"""Margin computation and PASS / MARGINAL / NEEDS_QP / FAIL verdict.

``margin_db = limit - measured``: positive = below the limit, negative = over.

For every point we build margin entries:

* ``final``     - the point's detector equals the limit's detector
                  (QP vs QP limit, AV vs AV limit, PK vs PK limit);
* ``pk_screen`` - a PK *peak* (local maximum of the PK trace) checked against a QP
                  or AV limit when no final measurement of that detector exists
                  within the match tolerance ``max(RBW, match_rel * f)``.

Verdict (first rule that applies):

1. ``FAIL``      any ``final`` entry has margin < 0
2. ``NEEDS_QP``  any ``pk_screen`` entry has margin < 0 (a QP/AV re-measurement is
                 required before a verdict can be given)
3. ``MARGINAL``  the smallest margin over all entries is < guard band
4. ``PASS``
"""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from emc_labops.core.limits import LimitTable
from emc_labops.core.peaks import find_peaks, spacing_ok
from emc_labops.core.types import Detector, Point, Verdict, round_db

DEFAULT_GUARD_BAND_DB = Decimal("3")
DEFAULT_MATCH_REL = Decimal("0.005")
DEFAULT_SPACING_REL = Decimal("0.005")


class EntryKind(StrEnum):
    FINAL = "final"
    PK_SCREEN = "pk_screen"


@dataclass(frozen=True, slots=True)
class MarginEntry:
    point: Point
    limit_detector: Detector
    limit_db: Decimal
    margin_db: Decimal
    kind: EntryKind

    @property
    def frequency_hz(self) -> Decimal:
        return self.point.frequency_hz

    @property
    def margin_rounded(self) -> Decimal:
        return round_db(self.margin_db)


@dataclass(frozen=True)
class Evaluation:
    verdict: Verdict
    guard_band_db: Decimal
    min_margin_db: Decimal | None
    entries: list[MarginEntry]
    worst: list[MarginEntry]
    failures: list[MarginEntry] = field(default_factory=list)
    needs_final: list[MarginEntry] = field(default_factory=list)

    @property
    def min_margin_rounded(self) -> Decimal | None:
        return None if self.min_margin_db is None else round_db(self.min_margin_db)


def margin_db(limit: Decimal, measured: Decimal) -> Decimal:
    return limit - measured


def match_tolerance(p: Point, match_rel: Decimal) -> Decimal:
    return max(p.rbw_hz or Decimal(0), p.frequency_hz * match_rel)


def _has_near(sorted_freqs: Sequence[Decimal], f: Decimal, tol: Decimal) -> bool:
    i = bisect_left(sorted_freqs, f - tol)
    return i < len(sorted_freqs) and sorted_freqs[i] <= f + tol


def compute_margins(
    points: Sequence[Point],
    table: LimitTable,
    *,
    match_rel: Decimal = DEFAULT_MATCH_REL,
) -> list[MarginEntry]:
    for p in points:
        if p.unit != table.unit:
            raise ValueError(f"unit {p.unit} does not match limit table unit {table.unit}")

    finals_by_det: dict[Detector, list[Decimal]] = defaultdict(list)
    for p in points:
        if p.detector is not Detector.PK:
            finals_by_det[p.detector].append(p.frequency_hz)
    for v in finals_by_det.values():
        v.sort()

    entries: list[MarginEntry] = []
    for p in points:
        lim = table.limit_at(p.frequency_hz, p.detector)
        if lim is not None:
            entries.append(
                MarginEntry(p, p.detector, lim, margin_db(lim, p.level), EntryKind.FINAL)
            )

    # PK screening at local maxima of each PK trace
    traces: dict[str, list[Point]] = defaultdict(list)
    for p in points:
        if p.detector is Detector.PK:
            traces[p.polarization].append(p)
    for trace in traces.values():
        trace.sort(key=lambda q: q.frequency_hz)
        for det in (Detector.QP, Detector.AV):
            if det not in table.detectors:
                continue
            idx = [
                i for i, q in enumerate(trace) if table.limit_at(q.frequency_hz, det) is not None
            ]
            if not idx:
                continue
            sub = [trace[i] for i in idx]
            excess = [q.level - (table.limit_at(q.frequency_hz, det) or Decimal(0)) for q in sub]
            for i in find_peaks([q.frequency_hz for q in sub], excess):
                q = sub[i]
                if _has_near(finals_by_det[det], q.frequency_hz, match_tolerance(q, match_rel)):
                    continue
                lim = table.limit_at(q.frequency_hz, det)
                assert lim is not None
                entries.append(
                    MarginEntry(q, det, lim, margin_db(lim, q.level), EntryKind.PK_SCREEN)
                )
    return entries


def pick_worst(
    entries: Sequence[MarginEntry],
    *,
    top_n: int = 10,
    min_spacing_hz: Decimal = Decimal(0),
    min_spacing_rel: Decimal = DEFAULT_SPACING_REL,
) -> list[MarginEntry]:
    """Worst (smallest-margin) entries with greedy frequency-spacing suppression across
    all traces.  Dense PK sweeps contribute only local minima of margin; sparse final
    (QP/AV) readings are all candidates."""
    groups: dict[tuple[Detector, str, Detector, EntryKind], list[MarginEntry]] = defaultdict(list)
    for e in entries:
        groups[(e.point.detector, e.point.polarization, e.limit_detector, e.kind)].append(e)
    cands: list[MarginEntry] = []
    for grp in groups.values():
        if grp[0].point.detector is not Detector.PK:
            cands.extend(grp)
            continue
        grp = sorted(grp, key=lambda e: e.frequency_hz)
        idx = find_peaks([e.frequency_hz for e in grp], [-e.margin_db for e in grp])
        cands.extend(grp[i] for i in idx)
    cands.sort(key=lambda e: (e.margin_db, e.frequency_hz))
    kept: list[MarginEntry] = []
    kept_f: list[Decimal] = []
    for e in cands:
        if spacing_ok(e.frequency_hz, kept_f, min_spacing_hz, min_spacing_rel):
            kept.append(e)
            kept_f.append(e.frequency_hz)
            if len(kept) >= top_n:
                break
    return kept


def verdict_of(entries: Sequence[MarginEntry], guard_band_db: Decimal) -> Verdict:
    if any(e.kind is EntryKind.FINAL and e.margin_db < 0 for e in entries):
        return Verdict.FAIL
    if any(e.kind is EntryKind.PK_SCREEN and e.margin_db < 0 for e in entries):
        return Verdict.NEEDS_QP
    if entries and min(e.margin_db for e in entries) < guard_band_db:
        return Verdict.MARGINAL
    return Verdict.PASS


def evaluate(
    points: Sequence[Point],
    table: LimitTable,
    *,
    guard_band_db: Decimal = DEFAULT_GUARD_BAND_DB,
    top_n: int = 10,
    min_spacing_hz: Decimal = Decimal(0),
    min_spacing_rel: Decimal = DEFAULT_SPACING_REL,
    match_rel: Decimal = DEFAULT_MATCH_REL,
) -> Evaluation:
    if guard_band_db < 0:
        raise ValueError("guard band must be >= 0")
    entries = compute_margins(points, table, match_rel=match_rel)
    worst = pick_worst(
        entries, top_n=top_n, min_spacing_hz=min_spacing_hz, min_spacing_rel=min_spacing_rel
    )
    return Evaluation(
        verdict=verdict_of(entries, guard_band_db),
        guard_band_db=guard_band_db,
        min_margin_db=min((e.margin_db for e in entries), default=None),
        entries=entries,
        worst=worst,
        failures=sorted(
            (e for e in entries if e.kind is EntryKind.FINAL and e.margin_db < 0),
            key=lambda e: e.margin_db,
        ),
        needs_final=sorted(
            (e for e in entries if e.kind is EntryKind.PK_SCREEN and e.margin_db < 0),
            key=lambda e: e.margin_db,
        ),
    )
