from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from emc_labops.core.limits import LimitTable, load_limit_dir, load_limit_table, select_table
from emc_labops.core.types import Detector

LIMIT_FILES = sorted((Path(__file__).resolve().parents[2] / "limits").glob("*.yaml"))


def test_expected_tables_present() -> None:
    stems = {p.stem for p in LIMIT_FILES}
    assert {
        "cispr32_classB_re_3m",
        "cispr32_classB_re_10m",
        "cispr32_classB_ce",
        "fcc15_classB_re_3m",
    } <= stems


@pytest.mark.parametrize("path", LIMIT_FILES, ids=lambda p: p.stem)
def test_limit_file_valid_and_annotated(path: Path) -> None:
    table = load_limit_table(path)
    header = path.read_text(encoding="utf-8").split("\n", 5)[:5]
    assert any(line.startswith("# Source:") for line in header)
    assert "需以正式標準核對" in path.read_text(encoding="utf-8")
    assert "需以正式標準核對" in table.verify_notice
    assert table.source


def _table(segments: list[dict[str, object]]) -> dict[str, object]:
    return {
        "name": "t",
        "standard": "X",
        "class": "B",
        "test_type": "CE",
        "unit": "dBuV",
        "source": "s",
        "verify_notice": "v",
        "segments": segments,
    }


SEG = {
    "f_start_hz": 1e6,
    "f_end_hz": 2e6,
    "level_start": 50,
    "level_end": 50,
    "interp": "flat",
    "detector": "QP",
}


@pytest.mark.parametrize(
    "bad",
    [
        {**SEG, "level_end": 40},  # flat must be flat
        {**SEG, "f_end_hz": 1e6},  # empty range
        {**SEG, "detector": "RMS"},
        {**SEG, "interp": "linear"},
        {**SEG, "extra": 1},
    ],
)
def test_bad_segments_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        LimitTable.model_validate(_table([bad]))


def test_overlap_rejected() -> None:
    with pytest.raises(ValidationError, match="overlapping"):
        LimitTable.model_validate(_table([SEG, {**SEG, "f_start_hz": 1.5e6, "f_end_hz": 3e6}]))


def test_overlap_allowed_across_detectors() -> None:
    LimitTable.model_validate(_table([SEG, {**SEG, "detector": "AV"}]))


def test_missing_source_rejected() -> None:
    data = _table([SEG])
    data["source"] = ""
    with pytest.raises(ValidationError):
        LimitTable.model_validate(data)


def test_select_table(root: Path) -> None:
    tables = list(load_limit_dir(root / "limits").values())
    t = select_table(tables, standard="cispr32", limit_class="b", test_type="RE", distance_m=10)
    assert t.limit_at(100e6, Detector.QP) == Decimal(30)
    ce = select_table(tables, standard="FCC Part 15", limit_class="B", test_type="CE")
    assert ce.limit_at(1e6, Detector.AV) == Decimal(46)
    with pytest.raises(LookupError):
        select_table(tables, standard="EN 55011", limit_class="A", test_type="RE")
