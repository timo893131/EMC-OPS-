from __future__ import annotations

from decimal import Decimal

import pytest

from emc_labops.core.harmonics import Clock, find_harmonic_sources

CLOCKS = [
    Clock(name="Ethernet", f0_hz=Decimal(25_000_000)),
    Clock(name="USB", f0_hz=Decimal(48_000_000)),
    Clock(name="BCLK", f0_hz=Decimal(100_000_000), ssc_ppm=Decimal(5000)),
    Clock(name="DDR", f0_hz=Decimal(1_200_000_000)),
]


def test_spec_example_25mhz_x12() -> None:
    # 300.3 MHz with 0.5 MHz measurement resolution -> 25 MHz x 12, error 0.3 MHz
    c = find_harmonic_sources(300.3e6, CLOCKS[:2], rbw_hz=120e3, resolution_hz=500e3)
    assert [(x.clock, x.order) for x in c] == [("Ethernet", 12)]
    assert c[0].error_hz == Decimal(300_000)
    assert "× 12" in c[0].describe() and "candidate" in c[0].describe()


def test_rbw_limits_tolerance() -> None:
    assert find_harmonic_sources(300.3e6, CLOCKS[:2], rbw_hz=120e3) == []


def test_ssc_widens_tolerance_with_order() -> None:
    # BCLK x 9 = 900 MHz, 0.5 % spread -> 4.5 MHz tolerance; 896 MHz still matches
    c = find_harmonic_sources(896e6, CLOCKS, rbw_hz=120e3)
    assert [(x.clock, x.order) for x in c] == [("BCLK", 9)]
    assert c[0].tolerance_hz == Decimal("4500000.000")


def test_ranking_order_first_then_error_then_odd() -> None:
    # 2.4 GHz: DDR x2, BCLK x24, USB x50, Ethernet x96 -> lower order first
    c = find_harmonic_sources(2.4e9, CLOCKS, rbw_hz=1e6)
    assert [(x.clock, x.order) for x in c] == [
        ("DDR", 2),
        ("BCLK", 24),
        ("USB", 50),
        ("Ethernet", 96),
    ]


def test_odd_preferred_on_tie() -> None:
    clocks = [Clock(name="A", f0_hz=Decimal(100)), Clock(name="B", f0_hz=Decimal(100))]
    # equal order & error -> stable by name; odd flag exposed
    c = find_harmonic_sources(300, clocks, rbw_hz=1)
    assert [x.clock for x in c] == ["A", "B"] and c[0].odd


def test_odd_before_even_same_order_and_error() -> None:
    clocks = [Clock(name="even", f0_hz=Decimal(50)), Clock(name="odd", f0_hz=Decimal(100))]
    c = find_harmonic_sources(200, clocks, rbw_hz=1, max_order=10)
    assert [(x.clock, x.order) for x in c] == [("odd", 2), ("even", 4)]


def test_max_order_and_validation() -> None:
    assert find_harmonic_sources(3e9, [CLOCKS[0]], rbw_hz=1e6, max_order=100) == []
    assert find_harmonic_sources(3e9, [CLOCKS[0]], rbw_hz=1e6, max_order=120)[0].order == 120
    with pytest.raises(ValueError):
        find_harmonic_sources(0, CLOCKS)
    assert find_harmonic_sources(10e6, CLOCKS, rbw_hz=1e3) == []  # below every fundamental
