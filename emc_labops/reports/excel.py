"""Excel export of the worst-point (peak) table, for existing Excel workflows."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from emc_labops import __version__
from emc_labops.core.types import round_db

if TYPE_CHECKING:
    from emc_labops.services import RunAnalysis

RED = PatternFill("solid", fgColor="FFC7CE")
HEADERS = [
    "#",
    "Frequency (MHz)",
    "Detector",
    "Polarization",
    "Level",
    "Limit detector",
    "Limit",
    "Margin (dB)",
    "Kind",
]


def peaks_xlsx(ra: RunAnalysis) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Peaks"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    for i, e in enumerate(ra.evaluation.worst, 1):
        ws.append(
            [
                i,
                round(float(e.frequency_hz) / 1e6, 4),
                e.point.detector.value,
                e.point.polarization,
                float(e.point.level),
                e.limit_detector.value,
                float(round_db(e.limit_db)),
                float(e.margin_rounded),
                e.kind.value,
            ]
        )
        if e.margin_db < 0:
            for c in ws[ws.max_row]:
                c.fill = RED
    for col, w in zip("ABCDEFGHI", (4, 16, 9, 12, 9, 13, 9, 12, 10), strict=True):
        ws.column_dimensions[col].width = w
    meta = wb.create_sheet("Run")
    r = ra.run
    ev = ra.evaluation
    for k, v in [
        ("run_id", r.run_id),
        ("product", r.product),
        ("build", r.build),
        ("test_type", r.test_type),
        ("standard", f"{r.standard} Class {r.limit_class}"),
        ("limit_table", ra.table.name),
        ("limit_source", ra.table.source),
        ("verify_notice", ra.table.verify_notice),
        ("verdict", ev.verdict.value),
        ("min_margin_db", None if ev.min_margin_rounded is None else float(ev.min_margin_rounded)),
        ("guard_band_db", float(ev.guard_band_db)),
        ("source_file", r.source_filename),
        ("source_sha256", r.source_sha256),
        ("tool_version", __version__),
    ]:
        meta.append([k, v])
    meta.column_dimensions["A"].width = 16
    meta.column_dimensions["B"].width = 70
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
