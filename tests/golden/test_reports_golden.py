"""Golden-file tests for reports.

Charts are rendered separately (their SVG bytes depend on the matplotlib version), so the
golden HTML is produced with ``chart=False`` and a fixed timestamp.
Regenerate after an intentional change with:  UPDATE_GOLDEN=1 pytest tests/golden
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from openpyxl import load_workbook

from emc_labops.config import load_settings
from emc_labops.reports import excel, html, pdf
from emc_labops.services import LabOps

GOLDEN = Path(__file__).with_name("data")
FIXED = dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.UTC)
UPDATE = os.environ.get("UPDATE_GOLDEN") == "1"


@pytest.fixture(scope="module")
def ops(demo_dir: Path, tmp_path_factory: pytest.TempPathFactory, root: Path) -> Iterator[LabOps]:
    db = tmp_path_factory.mktemp("golden") / "g.db"
    settings = load_settings(root / "config.yaml").model_copy(
        update={"database_url": f"sqlite:///{db}", "limits_dir": root / "limits"}
    )
    o = LabOps(settings)
    o.init()
    o.seed_demo(demo_dir)
    yield o
    o.db.engine.dispose()


def _fix(ops: LabOps, *run_ids: str) -> None:
    for rid in run_ids:
        ops.analysis(rid).run.imported_at = FIXED  # type: ignore[misc]


def _check(name: str, text: str) -> None:
    path = GOLDEN / name
    if UPDATE or not path.exists():
        path.write_text(text, encoding="utf-8")
        if not UPDATE:
            pytest.fail(f"golden file {name} created; re-run")
    assert text == path.read_text(encoding="utf-8"), f"{name} differs (UPDATE_GOLDEN=1 to refresh)"


def test_run_report_html(ops: LabOps) -> None:
    _fix(ops, "AUR-DVT-RE")
    _check(
        "run_report_AUR-DVT-RE.html",
        html.run_report(ops.analysis("AUR-DVT-RE"), generated_at=FIXED, chart=False),
    )


def test_compare_report_html(ops: LabOps) -> None:
    _fix(ops, "CIR-EVT-CE", "CIR-EVT-CE-R1")
    _check(
        "compare_report_CIR-EVT-CE.html",
        html.compare_report(
            ops.compare("CIR-EVT-CE", "CIR-EVT-CE-R1"), generated_at=FIXED, chart=False
        ),
    )


def test_peaks_xlsx(ops: LabOps) -> None:
    wb = load_workbook(io.BytesIO(excel.peaks_xlsx(ops.analysis("BOR-EVT-RE"))))
    cells = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb}
    cells["Run"] = [r for r in cells["Run"] if r[0] != "tool_version"]
    text = "\n".join(
        f"{sheet}: " + json.dumps(row, ensure_ascii=False)
        for sheet, rows in cells.items()
        for row in rows
    )
    _check("peaks_BOR-EVT-RE.txt", text + "\n")


def test_chart_and_pdf_present(ops: LabOps) -> None:
    ra = ops.analysis("AUR-EVT-RE")
    page = html.run_report(ra)
    assert page.count("<svg") == 1 and "Limit QP" in page
    blob = pdf.html_to_pdf(page)
    assert blob.startswith(b"%PDF") and len(blob) > 50_000
    from weasyprint import HTML

    assert len(HTML(string=page).render().pages) >= 2
