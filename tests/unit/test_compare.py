from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from emc_labops.core.compare import align, compare_runs
from emc_labops.core.limits import load_limit_dir, select_table
from emc_labops.core.meta import load_meta
from emc_labops.core.types import Detector, Verdict
from emc_labops.importers import import_file

from .helpers import pt, re_table

T = re_table()


def test_align_within_and_outside_tolerance() -> None:
    before = [pt(100, 40, "PK"), pt(200, 40, "PK"), pt(300, 40, "PK", pol="V")]
    after = [pt("100.05", 35, "PK"), pt(201, 40, "PK"), pt(300, 38, "PK", pol="H")]
    d = align(before, after)
    # 100.05 vs 100: 50 kHz <= max(RBW 120 kHz, 0.1 %) ; 201 vs 200: 1 MHz > 0.2 MHz
    # 300 H has no H trace partner at 300 (before is V)
    assert len(d) == 1
    assert d[0].delta_db == Decimal(-5)
    assert d[0].detector is Detector.PK and d[0].frequency_hz == Decimal("100050000.00")


def test_align_explicit_tolerance_and_nearest() -> None:
    before = [pt(100, 40), pt(101, 50)]
    after = [pt("100.9", 45)]
    d = align(before, after, tol_hz=Decimal(2_000_000))
    assert d[0].before.level == 50  # nearest, not first
    assert align([], after) == []


def test_compare_improvement_new_and_disappeared_peaks() -> None:
    before = [pt(100, 42), pt(300, 30), pt(500, 44)]
    after = [pt(100, 36), pt(300, 43), pt(500, 30)]
    c = compare_runs(before, after, T)
    assert c.before.verdict is Verdict.FAIL
    assert c.after.verdict is Verdict.PASS
    assert c.worst_margin_change_db == Decimal(6)  # -2 -> +4
    assert [e.frequency_hz for e in c.new_peaks] == [Decimal(300_000_000)]
    assert [e.frequency_hz for e in c.disappeared_peaks] == [Decimal(500_000_000)]
    assert "Worst margin -2.00 dB -> +4.00 dB" in c.summary()
    assert "FAIL -> PASS" in c.summary()


def test_compare_empty_has_no_change() -> None:
    c = compare_runs([], [], T)
    assert c.worst_margin_change_db is None
    assert "n/a" in c.summary()


def test_demo_rework_improves(demo_dir: Path, root: Path) -> None:
    runs = demo_dir / "runs"
    meta = load_meta(runs / "AUR-EVT-RE-R1.yaml")
    assert meta.parent_run_id == "AUR-EVT-RE"
    table = select_table(
        load_limit_dir(root / "limits").values(),
        standard=meta.standard,
        limit_class=meta.limit_class,
        test_type=meta.test_type,
        distance_m=meta.distance_m,
    )
    c = compare_runs(
        import_file(runs / "AUR-EVT-RE.csv").points,
        import_file(runs / "AUR-EVT-RE-R1.csv").points,
        table,
    )
    assert c.before.verdict is Verdict.FAIL
    assert c.after.verdict in (Verdict.PASS, Verdict.MARGINAL)
    assert c.worst_margin_change_db is not None and c.worst_margin_change_db > 5
    assert len(c.deltas) > 9000
