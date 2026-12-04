from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from emc_labops.core.limits import LimitSegment, load_limit_table
from emc_labops.core.types import Detector

LIM = Path(__file__).resolve().parents[2] / "limits"
CE = load_limit_table(LIM / "cispr32_classB_ce.yaml")
RE3 = load_limit_table(LIM / "cispr32_classB_re_3m.yaml")
FCC = load_limit_table(LIM / "fcc15_classB_re_3m.yaml")


@pytest.mark.parametrize(
    ("table", "f", "det", "expected"),
    [
        (RE3, 30e6, Detector.QP, 40),
        (RE3, 100e6, Detector.QP, 40),
        (RE3, 230e6, Detector.QP, 40),  # boundary: stricter of 40 / 47
        (RE3, 230_000_001, Detector.QP, 47),
        (RE3, 1e9, Detector.QP, 47),
        (RE3, 3e9, Detector.AV, 50),  # boundary 50 / 54
        (RE3, 3e9, Detector.PK, 70),
        (CE, 150e3, Detector.QP, 66),
        (CE, 500e3, Detector.QP, 56),  # log end == flat start
        (CE, 5e6, Detector.QP, 56),  # boundary 56 / 60
        (CE, 5e6, Detector.AV, 46),
        (CE, 30e6, Detector.AV, 50),
        (FCC, 88e6, Detector.QP, Decimal("40.0")),  # boundary 40 / 43.5
        (FCC, 216e6, Detector.QP, Decimal("43.5")),
        (FCC, 960e6, Detector.QP, Decimal("46.0")),
    ],
)
def test_limit_values(table, f, det, expected) -> None:  # type: ignore[no-untyped-def]
    assert table.limit_at(f, det) == Decimal(expected)


def test_outside_and_missing_detector() -> None:
    assert RE3.limit_at(29e6, Detector.QP) is None
    assert RE3.limit_at(7e9, Detector.AV) is None
    assert RE3.limit_at(100e6, Detector.AV) is None


def test_log_interp_geometric_midpoint() -> None:
    # at the geometric mean of 150 kHz and 500 kHz the log interpolation is exactly halfway
    f = (Decimal(150_000) * Decimal(500_000)).sqrt()
    assert abs(CE.limit_at(f, Detector.QP) - Decimal(61)) < Decimal("1e-20")  # type: ignore[operator]
    assert abs(CE.limit_at(f, Detector.AV) - Decimal(51)) < Decimal("1e-20")  # type: ignore[operator]


def test_log_interp_known_value() -> None:
    # 66 - 10*log10(f/0.15)/log10(0.5/0.15) at 0.3 MHz = 60.24 dBuV (commonly tabulated)
    v = CE.limit_at(300e3, Detector.QP)
    assert v is not None and v.quantize(Decimal("0.01")) == Decimal("60.24")


SEG = LimitSegment(
    f_start_hz=Decimal(150_000),
    f_end_hz=Decimal(500_000),
    level_start=Decimal(66),
    level_end=Decimal(56),
    interp="log",
    detector=Detector.QP,
)


@given(
    st.decimals(min_value=150_000, max_value=500_000, allow_nan=False, places=1),
    st.decimals(min_value=150_000, max_value=500_000, allow_nan=False, places=1),
)
def test_log_segment_monotone_and_bounded(a: Decimal, b: Decimal) -> None:
    lo, hi = sorted((a, b))
    va, vb = SEG.level_at(lo), SEG.level_at(hi)
    assert vb <= va
    assert Decimal(56) <= vb <= va <= Decimal(66)
