"""Worst-margin trend over builds of a product."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from emc_labops.core.types import Verdict


@dataclass(frozen=True, slots=True)
class TrendPoint:
    product: str
    build: str
    test_type: str
    run_id: str
    date: dt.date
    min_margin_db: Decimal | None
    verdict: Verdict


def worst_margin_trend(
    points: Iterable[TrendPoint],
) -> dict[tuple[str, str], list[TrendPoint]]:
    """Group by (product, test_type) and sort each series by date, then run_id."""
    series: dict[tuple[str, str], list[TrendPoint]] = defaultdict(list)
    for p in points:
        series[(p.product, p.test_type)].append(p)
    return {k: sorted(v, key=lambda p: (p.date, p.run_id)) for k, v in sorted(series.items())}
