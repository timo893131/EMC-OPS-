from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import HTMLResponse, Response

from emc_labops.api.deps import get_labops
from emc_labops.api.schemas import (
    AnalysisOut,
    CandidateOut,
    HarmonicHintOut,
    HarmonicsOut,
    LimitTableOut,
    MarginOut,
    RunOut,
    db,
)
from emc_labops.api.uploads import META_EXT, SCAN_EXT, parse_meta, read_limited, safe_name
from emc_labops.reports import excel, html, pdf
from emc_labops.services import HarmonicHint, LabOps, RunAnalysis

router = APIRouter(tags=["runs"])
Ops = Annotated[LabOps, Depends(get_labops)]


async def create_run_from_upload(
    ops: LabOps, scan: UploadFile, meta: UploadFile | None, overrides: dict[str, object]
) -> RunOut:
    max_bytes = ops.settings.max_upload_mb * 1024 * 1024
    scan_name = safe_name(scan.filename, SCAN_EXT)
    scan_data = await read_limited(scan, max_bytes)
    meta_data = b""
    if meta is not None and meta.filename:
        safe_name(meta.filename, META_EXT)
        meta_data = await read_limited(meta, 256 * 1024)
    run_meta = parse_meta(meta_data, overrides)
    run = ops.import_run(run_meta, scan_name, scan_data)
    return RunOut.of(run)


@router.post(
    "/runs",
    response_model=RunOut,
    status_code=201,
    summary="Upload a scan file plus metadata (YAML file and/or form fields)",
)
async def upload_run(
    ops: Ops,
    scan: Annotated[UploadFile, File(description="CSV or simulated instrument export")],
    meta: Annotated[UploadFile | None, File(description="metadata YAML")] = None,
    run_id: Annotated[str | None, Form()] = None,
    product: Annotated[str | None, Form()] = None,
    build: Annotated[str | None, Form()] = None,
    test_type: Annotated[str | None, Form()] = None,
    standard: Annotated[str | None, Form()] = None,
    limit_class: Annotated[str | None, Form(alias="class")] = None,
    distance_m: Annotated[str | None, Form()] = None,
    date: Annotated[str | None, Form()] = None,
    notes: Annotated[str | None, Form()] = None,
    parent_run_id: Annotated[str | None, Form()] = None,
) -> RunOut:
    overrides: dict[str, object] = {
        "run_id": run_id,
        "product": product,
        "build": build,
        "test_type": test_type,
        "standard": standard,
        "class": limit_class,
        "distance_m": distance_m,
        "date": date,
        "notes": notes,
        "parent_run_id": parent_run_id,
    }
    return await create_run_from_upload(ops, scan, meta, overrides)


@router.get("/runs", response_model=list[RunOut])
def list_runs(ops: Ops, product: str | None = None, test_type: str | None = None) -> list[RunOut]:
    return [RunOut.of(r) for r in ops.list_runs(product=product, test_type=test_type)]


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(ops: Ops, run_id: str) -> RunOut:
    return RunOut.of(ops.get_run(run_id))


def analysis_out(ra: RunAnalysis) -> AnalysisOut:
    ev = ra.evaluation
    return AnalysisOut(
        run_id=ra.run.run_id,
        verdict=ev.verdict.value,
        guard_band_db=float(ev.guard_band_db),
        min_margin_db=db(ev.min_margin_db),
        limit_table=LimitTableOut(
            key=ra.table_key,
            name=ra.table.name,
            source=ra.table.source,
            verify_notice=ra.table.verify_notice,
        ),
        points=len(ra.points),
        worst=[MarginOut.of(e) for e in ev.worst],
        failures=len(ev.failures),
        needs_final_measurement=[MarginOut.of(e) for e in ev.needs_final],
    )


@router.get("/runs/{run_id}/analysis", response_model=AnalysisOut)
def get_analysis(
    ops: Ops,
    run_id: str,
    guard_band_db: Annotated[Decimal | None, Query(ge=0, le=20)] = None,
    top_n: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> AnalysisOut:
    return analysis_out(ops.analysis(run_id, guard_band_db=guard_band_db, top_n=top_n))


@router.get(
    "/runs/{run_id}/harmonics",
    response_model=HarmonicsOut,
    summary="Clock-harmonic source candidates (speculative)",
)
def get_harmonics(
    ops: Ops, run_id: str, freq_hz: Annotated[Decimal | None, Query(gt=0)] = None
) -> HarmonicsOut:
    return harmonics_out(run_id, ops.harmonics(run_id, freq_hz))


def harmonics_out(run_id: str, hints: list[HarmonicHint]) -> HarmonicsOut:
    return HarmonicsOut(
        run_id=run_id,
        hints=[
            HarmonicHintOut(
                frequency_hz=float(h.frequency_hz),
                margin_db=db(h.margin_db),
                candidates=[CandidateOut.of(c) for c in h.candidates],
            )
            for h in hints
        ],
    )


@router.get("/runs/{run_id}/report.html", response_class=HTMLResponse, tags=["reports"])
def run_report_html(ops: Ops, run_id: str) -> HTMLResponse:
    return HTMLResponse(html.run_report(ops.analysis(run_id)))


@router.get("/runs/{run_id}/report.pdf", tags=["reports"])
def run_report_pdf(ops: Ops, run_id: str) -> Response:
    body = pdf.html_to_pdf(html.run_report(ops.analysis(run_id)))
    return Response(
        body,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.pdf"'},
    )


@router.get("/runs/{run_id}/peaks.xlsx", tags=["reports"])
def run_peaks_xlsx(ops: Ops, run_id: str) -> Response:
    return Response(
        excel.peaks_xlsx(ops.analysis(run_id)),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{run_id}-peaks.xlsx"'},
    )
