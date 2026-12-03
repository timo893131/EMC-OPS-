from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response

from emc_labops.api.deps import get_labops
from emc_labops.api.schemas import CompareOut, DeltaOut, MarginOut, db
from emc_labops.reports import html, pdf
from emc_labops.services import CompareResult, LabOps

router = APIRouter(tags=["compare"])
Ops = Annotated[LabOps, Depends(get_labops)]


def compare_out(cr: CompareResult, include_deltas: bool = False) -> CompareOut:
    c = cr.comparison
    return CompareOut(
        before_id=cr.before.run.run_id,
        after_id=cr.after.run.run_id,
        before_verdict=c.before.verdict.value,
        after_verdict=c.after.verdict.value,
        before_min_margin_db=db(c.before.min_margin_db),
        after_min_margin_db=db(c.after.min_margin_db),
        worst_margin_change_db=db(c.worst_margin_change_db),
        summary=c.summary(),
        aligned_points=len(c.deltas),
        new_peaks=[MarginOut.of(e) for e in c.new_peaks],
        disappeared_peaks=[MarginOut.of(e) for e in c.disappeared_peaks],
        deltas=[
            DeltaOut(
                frequency_hz=float(d.frequency_hz),
                detector=d.detector.value,
                polarization=d.polarization,
                before=float(d.before.level),
                after=float(d.after.level),
                delta_db=float(d.delta_db),
            )
            for d in c.deltas
        ]
        if include_deltas
        else None,
    )


@router.get("/compare", response_model=CompareOut)
def compare(
    ops: Ops, before: str, after: str, include_deltas: Annotated[bool, Query()] = False
) -> CompareOut:
    return compare_out(ops.compare(before, after), include_deltas)


@router.get("/compare/report.html", response_class=HTMLResponse, tags=["reports"])
def compare_report_html(ops: Ops, before: str, after: str) -> HTMLResponse:
    return HTMLResponse(html.compare_report(ops.compare(before, after)))


@router.get("/compare/report.pdf", tags=["reports"])
def compare_report_pdf(ops: Ops, before: str, after: str) -> Response:
    body = pdf.html_to_pdf(html.compare_report(ops.compare(before, after)))
    name = f"{before}_vs_{after}.pdf"
    return Response(
        body,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
