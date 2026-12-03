"""Plotly figure dicts for the web pages (rendered client-side by local plotly.js)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from emc_labops.charting import (
    LIMIT_COLORS,
    TRACE_COLORS,
    exceed_spans,
    limit_lines,
    series,
)
from emc_labops.core.trend import TrendPoint
from emc_labops.core.types import Detector

if TYPE_CHECKING:
    from emc_labops.services import CompareResult, RunAnalysis


def _layout(title: str, unit: str, log_x: bool = True) -> dict[str, Any]:
    return {
        "title": {"text": title},
        "xaxis": {"title": {"text": "Frequency (MHz)"}, "type": "log" if log_x else "linear"},
        "yaxis": {"title": {"text": f"Level ({unit})"}},
        "legend": {"orientation": "h", "y": -0.2},
        "margin": {"l": 60, "r": 20, "t": 50, "b": 40},
        "height": 520,
    }


def spectrum(ra: RunAnalysis) -> str:
    ev = ra.evaluation
    data: list[dict[str, Any]] = []
    for i, s in enumerate(series(ra.points)):
        if s.detector is Detector.PK:
            data.append(
                {
                    "type": "scattergl",
                    "mode": "lines",
                    "name": s.name,
                    "x": s.x_mhz,
                    "y": s.y,
                    "line": {"width": 1, "color": TRACE_COLORS[i % 4]},
                }
            )
        else:
            data.append(
                {
                    "type": "scatter",
                    "mode": "markers",
                    "name": s.name,
                    "x": s.x_mhz,
                    "y": s.y,
                    "marker": {"symbol": "diamond", "size": 8},
                }
            )
    for det, (xs, ys) in limit_lines(ra.table).items():
        data.append(
            {
                "type": "scatter",
                "mode": "lines",
                "name": f"Limit {det}",
                "x": xs,
                "y": ys,
                "line": {"color": LIMIT_COLORS[det], "width": 2, "dash": "dash"},
            }
        )
    worst = ev.worst
    data.append(
        {
            "type": "scatter",
            "mode": "markers+text",
            "name": "Worst points",
            "x": [float(e.frequency_hz) / 1e6 for e in worst],
            "y": [float(e.point.level) for e in worst],
            "text": [str(i + 1) for i in range(len(worst))],
            "textposition": "top center",
            "marker": {"symbol": "circle-open", "size": 14, "color": "black"},
        }
    )
    layout = _layout(f"{ra.run.run_id} — {ra.table.name}", ra.table.unit.value)
    layout["shapes"] = [
        {
            "type": "rect",
            "xref": "x",
            "yref": "paper",
            "x0": a,
            "x1": b,
            "y0": 0,
            "y1": 1,
            "fillcolor": "rgba(214,39,40,0.15)",
            "line": {"width": 0},
        }
        for a, b in exceed_spans(ev)
    ]
    return json.dumps({"data": data, "layout": layout})


def compare(cr: CompareResult) -> str:
    data: list[dict[str, Any]] = []
    for label, ra, dash in (("before", cr.before, "dot"), ("after", cr.after, "solid")):
        for s in series(ra.points):
            if s.detector is not Detector.PK:
                continue
            data.append(
                {
                    "type": "scattergl",
                    "mode": "lines",
                    "name": f"{label} {s.name}",
                    "x": s.x_mhz,
                    "y": s.y,
                    "line": {"width": 1, "dash": dash},
                }
            )
    for det, (xs, ys) in limit_lines(cr.after.table).items():
        data.append(
            {
                "type": "scatter",
                "mode": "lines",
                "name": f"Limit {det}",
                "x": xs,
                "y": ys,
                "line": {"color": LIMIT_COLORS[det], "width": 2, "dash": "dash"},
            }
        )
    d = [x for x in cr.comparison.deltas if x.detector is Detector.PK]
    data.append(
        {
            "type": "scattergl",
            "mode": "lines",
            "name": "Δ dB (after − before, PK)",
            "x": [float(x.frequency_hz) / 1e6 for x in d],
            "y": [float(x.delta_db) for x in d],
            "yaxis": "y2",
            "line": {"width": 1, "color": "#444"},
        }
    )
    layout = _layout(f"{cr.before.run.run_id} → {cr.after.run.run_id}", cr.after.table.unit.value)
    layout["yaxis"]["domain"] = [0.38, 1]
    layout["yaxis2"] = {"domain": [0, 0.3], "title": {"text": "Δ dB"}, "zeroline": True}
    layout["height"] = 680
    return json.dumps({"data": data, "layout": layout})


def trend(series_map: dict[tuple[str, str], list[TrendPoint]]) -> str:
    data = []
    for (product, tt), pts in series_map.items():
        data.append(
            {
                "type": "scatter",
                "mode": "lines+markers",
                "name": f"{product} {tt}",
                "x": [p.build for p in pts],
                "y": [None if p.min_margin_db is None else float(p.min_margin_db) for p in pts],
                "text": [f"{p.run_id}: {p.verdict}" for p in pts],
            }
        )
    layout = {
        "title": {"text": "Worst margin by build"},
        "xaxis": {"title": {"text": "Build"}, "type": "category"},
        "yaxis": {"title": {"text": "Worst margin (dB)"}, "zeroline": True},
        "shapes": [
            {
                "type": "line",
                "xref": "paper",
                "x0": 0,
                "x1": 1,
                "y0": 0,
                "y1": 0,
                "line": {"color": "red", "dash": "dash"},
            }
        ],
        "height": 460,
    }
    return json.dumps({"data": data, "layout": layout})
