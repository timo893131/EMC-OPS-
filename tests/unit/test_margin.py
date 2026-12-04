from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from emc_labops.core.margin import EntryKind, evaluate, margin_db, verdict_of
from emc_labops.core.types import Unit, Verdict, round_db

from .helpers import pt, re_table

T = re_table()


def test_margin_definition_and_rounding() -> None:
    assert margin_db(Decimal(40), Decimal("42.345")) == Decimal("-2.345")
    assert round_db(Decimal("-2.345")) == Decimal("-2.35")  # half-up away from zero
    assert round_db(Decimal("2.345")) == Decimal("2.35")
    assert round_db(Decimal("2.344")) == Decimal("2.34")


def test_fail_on_qp_over_limit() -> None:
    ev = evaluate([pt(100, "40.01")], T)
    assert ev.verdict is Verdict.FAIL
    assert ev.min_margin_rounded == Decimal("-0.01")
    assert len(ev.failures) == 1


def test_fail_on_av_over_limit() -> None:
    ev = evaluate([pt(2000, 51, "AV", rbw=1e6)], T)
    assert ev.verdict is Verdict.FAIL


def test_fail_on_pk_over_pk_limit() -> None:
    ev = evaluate([pt(2000, 71, "PK", rbw=1e6), pt(2000, 40, "AV", rbw=1e6)], T)
    assert ev.verdict is Verdict.FAIL


def test_exactly_on_limit_is_marginal_not_fail() -> None:
    ev = evaluate([pt(100, 40)], T)
    assert ev.verdict is Verdict.MARGINAL
    assert ev.min_margin_db == 0


@pytest.mark.parametrize(
    ("level", "gb", "verdict"),
    [
        ("37.01", "3", Verdict.MARGINAL),
        ("37", "3", Verdict.PASS),
        ("38", "1", Verdict.PASS),
        ("39.5", "0", Verdict.PASS),
    ],
)
def test_guard_band(level: str, gb: str, verdict: Verdict) -> None:
    assert evaluate([pt(100, level)], T, guard_band_db=Decimal(gb)).verdict is verdict


def test_negative_guard_band_rejected() -> None:
    with pytest.raises(ValueError):
        evaluate([pt(100, 30)], T, guard_band_db=Decimal(-1))


def test_needs_qp_when_pk_over_qp_limit_without_qp() -> None:
    pts = [pt(99.8, 30, "PK"), pt(100, 42, "PK"), pt(100.2, 30, "PK")]
    ev = evaluate(pts, T)
    assert ev.verdict is Verdict.NEEDS_QP
    assert [e.kind for e in ev.needs_final] == [EntryKind.PK_SCREEN]
    assert ev.needs_final[0].margin_rounded == Decimal("-2.00")


def test_pk_over_qp_limit_with_passing_qp_is_ok() -> None:
    pts = [pt(99.8, 30, "PK"), pt(100, 42, "PK"), pt(100.2, 30, "PK"), pt("100.1", "35", "QP")]
    ev = evaluate(pts, T)
    assert ev.verdict is Verdict.PASS
    assert not ev.needs_final


def test_qp_too_far_away_does_not_cover_pk_peak() -> None:
    pts = [pt(99.8, 30, "PK"), pt(100, 42, "PK"), pt(100.2, 30, "PK"), pt(120, 35, "QP")]
    assert evaluate(pts, T).verdict is Verdict.NEEDS_QP


def test_fail_has_priority_over_needs_qp() -> None:
    pts = [pt(100, 42, "PK"), pt(150, 41, "QP")]
    assert evaluate(pts, T).verdict is Verdict.FAIL


def test_pk_screen_only_at_local_maxima() -> None:
    # skirt points of a peak are not screened separately
    pts = [
        pt(99.6, 41, "PK"),
        pt(99.8, 43, "PK"),
        pt(100, 45, "PK"),
        pt(100.2, 43, "PK"),
        pt(100.4, 41, "PK"),
    ]
    ev = evaluate(pts, T)
    assert len(ev.needs_final) == 1
    assert ev.needs_final[0].frequency_hz == Decimal(100_000_000)


def test_unit_mismatch_rejected() -> None:
    with pytest.raises(ValueError, match="unit"):
        evaluate([pt(100, 30, unit=Unit.DBUV)], T)


def test_empty_and_out_of_range() -> None:
    assert evaluate([], T).verdict is Verdict.PASS
    ev = evaluate([pt(10, 99)], T)  # below table start -> ignored
    assert ev.verdict is Verdict.PASS and ev.min_margin_db is None
    assert ev.min_margin_rounded is None


def test_worst_list_spacing_and_order() -> None:
    pts = [pt(100, 39), pt("100.1", "38.5"), pt(300, 45), pt(500, 30)]
    ev = evaluate(pts, T, top_n=10)
    freqs = [e.frequency_hz / 1_000_000 for e in ev.worst]
    assert freqs[0] == 100  # margin 1
    assert 300 in freqs and 500 in freqs
    assert Decimal("100.1") not in freqs  # within 0.5 % of a worse kept point
    assert [e.margin_db for e in ev.worst] == sorted(e.margin_db for e in ev.worst)


def test_verdict_of_empty() -> None:
    assert verdict_of([], Decimal(3)) is Verdict.PASS


levels = st.decimals(min_value=-20, max_value=120, places=2, allow_nan=False)


@given(levels, levels)
def test_margin_monotonically_decreases_with_measured(a: Decimal, b: Decimal) -> None:
    lo, hi = sorted((a, b))
    lim = T.limit_at(100e6, pt(100, 0).detector)
    assert lim is not None
    assert margin_db(lim, hi) <= margin_db(lim, lo)
    m_lo = evaluate([pt(100, lo)], T).min_margin_db
    m_hi = evaluate([pt(100, hi)], T).min_margin_db
    assert m_lo is not None and m_hi is not None
    assert m_hi <= m_lo
    assert m_lo - m_hi == hi - lo


SEVERITY = {Verdict.PASS: 0, Verdict.MARGINAL: 1, Verdict.NEEDS_QP: 2, Verdict.FAIL: 3}


@given(levels, levels, st.sampled_from(["PK", "QP"]))
def test_raising_level_never_improves_verdict(a: Decimal, b: Decimal, det: str) -> None:
    lo, hi = sorted((a, b))
    v_lo = evaluate([pt(100, lo, det)], T).verdict
    v_hi = evaluate([pt(100, hi, det)], T).verdict
    assert SEVERITY[v_hi] >= SEVERITY[v_lo]
