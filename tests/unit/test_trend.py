from __future__ import annotations

import datetime as dt
from decimal import Decimal

from emc_labops.core.trend import TrendPoint, worst_margin_trend
from emc_labops.core.types import Verdict


def test_trend_groups_and_sorts() -> None:
    pts = [
        TrendPoint("P", "PVT", "RE", "P-PVT", dt.date(2026, 11, 1), Decimal(4), Verdict.PASS),
        TrendPoint("P", "EVT", "RE", "P-EVT", dt.date(2026, 9, 1), Decimal(-3), Verdict.FAIL),
        TrendPoint("P", "EVT", "CE", "P-EVT-CE", dt.date(2026, 9, 1), Decimal(1), Verdict.MARGINAL),
    ]
    s = worst_margin_trend(pts)
    assert list(s) == [("P", "CE"), ("P", "RE")]
    assert [p.build for p in s[("P", "RE")]] == ["EVT", "PVT"]
