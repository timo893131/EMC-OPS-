"""Chart data shared by the interactive (Plotly) and static (matplotlib) renderers."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from emc_labops.core.limits import LimitTable
from emc_labops.core.margin import Evaluation
from emc_labops.core.types import Detector, Point

DET_ORDER = (Detector.QP, Detector.AV, Detector.PK)
LIMIT_COLORS = {Detector.QP: "#d62728", Detector.AV: "#ff7f0e", Detector.PK: "#9467bd"}
TRACE_COLORS = ["#1f77b4", "#2ca02c", "#17becf", "#8c564b"]


@dataclass
class Series:
    name: str
    x_mhz: list[float]
    y: list[float]
    detector: Detector
    polarization: str


def limit_lines(table: LimitTable) -> dict[Detector, tuple[list[float | None], list[float | None]]]:
    """Polyline per detector; log segments are sampled, gaps become None."""
    out: dict[Detector, tuple[list[float | None], list[float | None]]] = {}
    for det in DET_ORDER:
        segs = sorted((s for s in table.segments if s.detector == det), key=lambda s: s.f_start_hz)
        if not segs:
            continue
        xs: list[float | None] = []
        ys: list[float | None] = []
        prev_end: Decimal | None = None
        for s in segs:
            if prev_end is not None and s.f_start_hz != prev_end:
                xs.append(None)
                ys.append(None)
            n = 24 if s.interp == "log" else 1
            ratio = (s.f_end_hz / s.f_start_hz) ** (Decimal(1) / n)
            f = s.f_start_hz
            for _ in range(n + 1):
                xs.append(float(f) / 1e6)
                ys.append(float(s.level_at(min(f, s.f_end_hz))))
                f *= ratio
            prev_end = s.f_end_hz
        out[det] = (xs, ys)
    return out


def series(points: list[Point]) -> list[Series]:
    groups: dict[tuple[Detector, str], list[Point]] = defaultdict(list)
    for p in points:
        groups[p.trace_key].append(p)
    out = []
    for (det, pol), pts in sorted(groups.items(), key=lambda kv: (kv[0][0] != Detector.PK, kv[0])):
        pts.sort(key=lambda p: p.frequency_hz)
        out.append(
            Series(
                f"{det} {pol}".strip(),
                [float(p.frequency_hz) / 1e6 for p in pts],
                [float(p.level) for p in pts],
                det,
                pol,
            )
        )
    return out


def exceed_spans(ev: Evaluation) -> list[tuple[float, float]]:
    """Frequency spans (MHz) around points that are over a limit."""
    spans = []
    for e in [*ev.failures, *ev.needs_final]:
        f = float(e.frequency_hz) / 1e6
        w = max(f * 0.01, 0.01)
        spans.append((f - w, f + w))
    return spans
