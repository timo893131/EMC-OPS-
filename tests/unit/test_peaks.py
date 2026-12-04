from __future__ import annotations

from decimal import Decimal as D

import pytest

from emc_labops.core.peaks import find_peaks

F = [D(i) for i in range(10)]


def test_local_maxima_strongest_first() -> None:
    v = [D(x) for x in (0, 5, 0, 1, 7, 1, 0, 3, 0, 2)]
    assert find_peaks(F, v) == [4, 1, 7, 9]


def test_threshold_and_top_n() -> None:
    v = [D(x) for x in (0, 5, 0, 1, 7, 1, 0, 3, 0, 2)]
    assert find_peaks(F, v, threshold=D(3)) == [4, 1, 7]
    assert find_peaks(F, v, top_n=2) == [4, 1]


def test_min_spacing_absolute_and_relative() -> None:
    v = [D(x) for x in (0, 5, 0, 1, 7, 1, 0, 3, 0, 2)]
    assert find_peaks(F, v, min_spacing_hz=D(4)) == [4, 9]
    assert find_peaks(F, v, min_spacing_rel=D("0.5")) == [4, 1, 9]


def test_edges_single_and_plateau() -> None:
    assert find_peaks([D(1)], [D(3)]) == [0]
    assert find_peaks([D(1), D(2)], [D(3), D(1)]) == [0]
    assert find_peaks([D(1), D(2), D(3)], [D(1), D(4), D(4)], min_spacing_hz=D(2)) == [1]
    assert find_peaks([], []) == []


def test_length_mismatch() -> None:
    with pytest.raises(ValueError):
        find_peaks([D(1)], [])
