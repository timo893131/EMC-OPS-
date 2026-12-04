"""Static SVG charts for HTML/PDF reports (matplotlib, deterministic output)."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from emc_labops.charting import (  # noqa: E402
    LIMIT_COLORS,
    TRACE_COLORS,
    exceed_spans,
    limit_lines,
    series,
)
from emc_labops.core.types import Detector  # noqa: E402

if TYPE_CHECKING:
    from emc_labops.services import CompareResult, RunAnalysis

plt.rcParams.update({"svg.hashsalt": "emc-labops", "font.size": 8, "svg.fonttype": "none"})


def _svg(fig: plt.Figure) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", metadata={"Date": None, "Creator": None}, bbox_inches="tight")
    plt.close(fig)
    svg = buf.getvalue()
    return svg[svg.index("<svg") :]


def _limits(ax: plt.Axes, ra: RunAnalysis) -> None:
    for det, (xs, ys) in limit_lines(ra.table).items():
        ax.plot(
            [float("nan") if x is None else x for x in xs],
            [float("nan") if y is None else y for y in ys],
            "--",
            color=LIMIT_COLORS[det],
            lw=1.2,
            label=f"Limit {det}",
        )


def spectrum_svg(ra: RunAnalysis) -> str:
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    for i, s in enumerate(series(ra.points)):
        if s.detector is Detector.PK:
            ax.plot(s.x_mhz, s.y, lw=0.6, color=TRACE_COLORS[i % 4], label=s.name)
        else:
            ax.plot(s.x_mhz, s.y, "D", ms=3.5, label=s.name)
    _limits(ax, ra)
    for a, b in exceed_spans(ra.evaluation):
        ax.axvspan(a, b, color="#d62728", alpha=0.15, lw=0)
    for i, e in enumerate(ra.evaluation.worst, 1):
        x, y = float(e.frequency_hz) / 1e6, float(e.point.level)
        ax.plot(x, y, "o", mfc="none", mec="black", ms=7)
        ax.annotate(str(i), (x, y), textcoords="offset points", xytext=(0, 6), ha="center")
    ax.set_xscale("log")
    ax.set_xlabel("Frequency (MHz)")
    ax.set_ylabel(f"Level ({ra.table.unit})")
    ax.grid(True, which="both", lw=0.3, alpha=0.5)
    ax.legend(fontsize=6, ncol=4, loc="upper left")
    return _svg(fig)


def compare_svg(cr: CompareResult) -> str:
    fig, (ax, ax2) = plt.subplots(
        2, 1, figsize=(7.5, 4.8), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]}
    )
    for label, ra, ls in (("before", cr.before, ":"), ("after", cr.after, "-")):
        for s in series(ra.points):
            if s.detector is Detector.PK:
                ax.plot(s.x_mhz, s.y, ls, lw=0.6, label=f"{label} {s.name}")
    _limits(ax, cr.after)
    ax.set_xscale("log")
    ax.set_ylabel(f"Level ({cr.after.table.unit})")
    ax.grid(True, which="both", lw=0.3, alpha=0.5)
    ax.legend(fontsize=6, ncol=3, loc="upper left")
    d = [x for x in cr.comparison.deltas if x.detector is Detector.PK]
    ax2.plot(
        [float(x.frequency_hz) / 1e6 for x in d],
        [float(x.delta_db) for x in d],
        lw=0.5,
        color="#444",
    )
    ax2.axhline(0, color="black", lw=0.6)
    ax2.set_ylabel("Δ dB")
    ax2.set_xlabel("Frequency (MHz)")
    ax2.grid(True, which="both", lw=0.3, alpha=0.5)
    return _svg(fig)
