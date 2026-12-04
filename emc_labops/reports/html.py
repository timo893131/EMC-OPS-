"""HTML reports (self-contained, static SVG charts)."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from jinja2 import Environment, PackageLoader, select_autoescape

from emc_labops import __version__
from emc_labops.core.types import round_db
from emc_labops.reports.charts import compare_svg, spectrum_svg

if TYPE_CHECKING:
    from emc_labops.services import CompareResult, RunAnalysis

ENV = Environment(
    loader=PackageLoader("emc_labops.reports", "templates"), autoescape=select_autoescape(["html"])
)


def _mhz(v: object) -> str:
    return f"{float(v) / 1e6:.4f}"  # type: ignore[arg-type]


def _db(v: object) -> str:
    return "n/a" if v is None else f"{round_db(v):+.2f}"  # type: ignore[arg-type]


ENV.filters["mhz"] = _mhz
ENV.filters["db"] = _db


def _now(generated_at: dt.datetime | None) -> str:
    t = generated_at or dt.datetime.now(dt.UTC)
    return t.strftime("%Y-%m-%d %H:%M:%S UTC")


def run_report(
    ra: RunAnalysis, *, generated_at: dt.datetime | None = None, chart: bool = True
) -> str:
    return ENV.get_template("run_report.html").render(
        ra=ra,
        run=ra.run,
        ev=ra.evaluation,
        table=ra.table,
        chart=spectrum_svg(ra) if chart else "<!-- chart -->",
        generated_at=_now(generated_at),
        version=__version__,
    )


def compare_report(
    cr: CompareResult, *, generated_at: dt.datetime | None = None, chart: bool = True
) -> str:
    return ENV.get_template("compare_report.html").render(
        cr=cr,
        b=cr.before,
        a=cr.after,
        cmp=cr.comparison,
        chart=compare_svg(cr) if chart else "<!-- chart -->",
        generated_at=_now(generated_at),
        version=__version__,
    )
