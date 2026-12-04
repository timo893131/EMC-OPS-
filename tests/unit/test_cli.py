from __future__ import annotations

import json
from pathlib import Path

import pytest

from emc_labops.cli import main


def test_validate_limits(root: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main(["validate-limits", str(root / "limits")]) == 0
    assert "OK" in capsys.readouterr().out
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: x\n", encoding="utf-8")
    assert main(["validate-limits", str(bad)]) == 1
    assert main(["validate-limits", str(tmp_path / "empty")]) == 1


def test_analyze_json(demo_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["analyze", str(demo_dir / "runs" / "AUR-DVT-RE.csv"), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "NEEDS_QP"
    assert out["run_id"] == "AUR-DVT-RE"
    assert len(out["sha256"]) == 64
    assert out["needs_final_measurement"][0]["kind"] == "pk_screen"


def test_analyze_text_with_explicit_limits(
    demo_dir: Path, root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(
        [
            "analyze",
            str(demo_dir / "runs" / "AUR-DVT-CE-SIM.dat"),
            "--limits",
            str(root / "limits" / "cispr32_classB_ce.yaml"),
            "--guard-band",
            "6",
            "--top",
            "3",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0 and "Verdict: MARGINAL" in out and "guard band 6 dB" in out


def test_analyze_needs_qp_text(demo_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["analyze", str(demo_dir / "runs" / "AUR-DVT-RE.csv")]) == 0
    assert "re-measurement needed" in capsys.readouterr().out


def test_compare(demo_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runs = demo_dir / "runs"
    assert main(["compare", str(runs / "AUR-EVT-RE.csv"), str(runs / "AUR-EVT-RE-R1.csv")]) == 0
    assert "Worst margin -3.70 dB -> +2.57 dB" in capsys.readouterr().out
    assert (
        main(["compare", str(runs / "AUR-EVT-RE.csv"), str(runs / "AUR-EVT-RE-R1.csv"), "--json"])
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["worst_margin_change_db"] == "6.27"


def test_harmonics(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["harmonics", "336"]) == 0
    assert "USB2 PLL ref (48 MHz) × 7" in capsys.readouterr().out
    assert main(["harmonics", "31.7", "--rbw", "1000"]) == 0
    assert "none within tolerance" in capsys.readouterr().out


def test_errors_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text(
        "frequency_hz,level,unit,detector,polarization,height_cm,azimuth_deg\nx,1,dBuV,PK,L1,,\n",
        encoding="utf-8",
    )
    assert main(["analyze", str(bad), "--limits", "limits/cispr32_classB_ce.yaml"]) == 2
    assert "row 2, column 'frequency_hz'" in capsys.readouterr().err
    good = tmp_path / "good.csv"
    good.write_text(
        "frequency_hz,level,unit,detector,polarization,height_cm,azimuth_deg\n"
        "150000,1,dBuV,PK,L1,,\n",
        encoding="utf-8",
    )
    assert main(["analyze", str(good)]) == 2  # no metadata, no --limits
    assert "pass --meta or --limits" in capsys.readouterr().err


def test_cli_ask(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    demo_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from emc_labops.cli import main

    monkeypatch.setenv("EMC_LABOPS_DATABASE_URL", f"sqlite:///{tmp_path / 'ask.db'}")
    monkeypatch.setenv("EMC_LABOPS_SEED_DEMO", "true")
    monkeypatch.setenv("EMC_LABOPS_EMBEDDING_MODEL_DIR", str(tmp_path / "none"))
    assert main(["ask", "展頻時脈的原理", "--demo-dir", str(demo_dir)]) == 0
    out = capsys.readouterr().out
    assert "[1] notes/spread-spectrum.md" in out
    assert main(["ask", "chocolate cake", "--json", "--demo-dir", str(demo_dir)]) == 0
    assert '"refused": true' in capsys.readouterr().out
