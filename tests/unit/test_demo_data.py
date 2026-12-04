from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

from emc_labops import demo as generate_demo_data
from emc_labops.core.meta import load_meta
from emc_labops.importers import import_file


def _digest(d: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(d.rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def test_counts(demo_dir: Path) -> None:
    metas = sorted((demo_dir / "runs").glob("*.yaml"))
    # 3 products x 3 builds x (RE, CE) + 3 rework runs
    assert len(metas) == 21
    cases = yaml.safe_load((demo_dir / "cases.yaml").read_text(encoding="utf-8"))
    assert 10 <= len(cases) <= 15


def test_reproducible(demo_dir: Path, tmp_path: Path) -> None:
    generate_demo_data.generate(tmp_path)
    assert _digest(tmp_path) == _digest(demo_dir)


def test_all_runs_import_and_meta_valid(demo_dir: Path) -> None:
    for meta_path in sorted((demo_dir / "runs").glob("*.yaml")):
        meta = load_meta(meta_path)
        assert "SYNTHETIC" in meta.notes
        res = import_file(meta_path.with_suffix(".csv"))
        assert len(res.points) > 1000
        if meta.parent_run_id:
            assert (demo_dir / "runs" / f"{meta.parent_run_id}.yaml").exists()


def test_re_scan_is_about_10k_points(demo_dir: Path) -> None:
    res = import_file(demo_dir / "runs" / "AUR-EVT-RE.csv")
    assert 9_000 <= len(res.points) <= 12_000


def test_sim_instrument_file_matches_csv(demo_dir: Path) -> None:
    a = import_file(demo_dir / "runs" / "AUR-DVT-CE.csv")
    b = import_file(demo_dir / "runs" / "AUR-DVT-CE-SIM.dat")
    assert b.importer == "sim_instrument"
    key = lambda p: (p.detector, p.polarization, p.frequency_hz)  # noqa: E731
    assert sorted((key(p), p.level) for p in a.points) == sorted(
        (key(p), p.level) for p in b.points
    )
