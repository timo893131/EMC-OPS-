"""Server-rendered pages (Jinja2 + Plotly, no external CDN: works offline)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from emc_labops import __version__
from emc_labops.api.deps import get_labops
from emc_labops.api.routes_runs import create_run_from_upload
from emc_labops.db.repo import DuplicateRunError
from emc_labops.importers import ImportValidationError
from emc_labops.reports.html import _db, _mhz
from emc_labops.services import LabOps, NotFoundError
from emc_labops.web import charts

templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))
templates.env.filters["db"] = _db
templates.env.filters["mhz"] = _mhz
templates.env.globals["version"] = __version__

router = APIRouter(include_in_schema=False)
Ops = Annotated[LabOps, Depends(get_labops)]


def _render(request: Request, name: str, status_code: int = 200, **ctx: object) -> HTMLResponse:
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


@lru_cache(maxsize=1)
def _plotly_js() -> str:
    from plotly.offline import get_plotlyjs

    return get_plotlyjs()


@router.get("/static/plotly.min.js")
def plotly_js() -> Response:
    return Response(
        _plotly_js(),
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/", response_class=HTMLResponse)
def index(request: Request, ops: Ops, product: str = "", test_type: str = "") -> HTMLResponse:
    all_runs = ops.list_runs()
    runs = ops.list_runs(product=product or None, test_type=test_type or None)
    rows = [(r, *ops.summary(r)) for r in runs]
    products = sorted({r.product for r in all_runs})
    return _render(
        request, "index.html", rows=rows, products=products, product=product, test_type=test_type
    )


@router.get("/ui/upload", response_class=HTMLResponse)
def upload_form(request: Request, ops: Ops) -> HTMLResponse:
    return _render(request, "upload.html", max_mb=ops.settings.max_upload_mb)


@router.post("/ui/upload", response_model=None)
async def upload_submit(
    request: Request,
    ops: Ops,
    scan: Annotated[UploadFile, File()],
    meta: Annotated[UploadFile | None, File()] = None,
) -> Response:
    form = await request.form()
    keys = (
        "run_id",
        "product",
        "build",
        "test_type",
        "standard",
        "class",
        "distance_m",
        "date",
        "notes",
        "parent_run_id",
    )
    overrides = {k: form.get(k) for k in keys}
    try:
        run = await create_run_from_upload(ops, scan, meta, overrides)
    except ImportValidationError as exc:
        return _render(
            request,
            "upload.html",
            422,
            max_mb=ops.settings.max_upload_mb,
            message="匯入失敗：檔案驗證錯誤",
            errors=exc.errors,
        )
    except HTTPException as exc:
        return _render(
            request,
            "upload.html",
            exc.status_code,
            max_mb=ops.settings.max_upload_mb,
            message=f"上傳失敗：{exc.detail}",
            errors=[],
        )
    except (DuplicateRunError, NotFoundError, ValueError) as exc:
        return _render(
            request,
            "upload.html",
            409 if isinstance(exc, DuplicateRunError) else 422,
            max_mb=ops.settings.max_upload_mb,
            message=f"上傳失敗：{exc}",
            errors=[],
        )
    return RedirectResponse(f"/ui/runs/{run.run_id}", status_code=303)


@router.get("/ui/runs/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, ops: Ops, run_id: str) -> HTMLResponse:
    ra = ops.analysis(run_id)
    return _render(
        request,
        "run.html",
        ra=ra,
        run=ra.run,
        ev=ra.evaluation,
        table=ra.table,
        hints=ops.harmonics(run_id),
        figure=charts.spectrum(ra),
    )


@router.get("/ui/compare", response_class=HTMLResponse)
def compare_page(request: Request, ops: Ops, before: str = "", after: str = "") -> HTMLResponse:
    runs = ops.list_runs()
    if not before or not after:
        rework = next((r for r in runs if r.parent_run_id), None)
        if rework and rework.parent_run_id:
            before, after = rework.parent_run_id, rework.run_id
        return _render(request, "compare.html", runs=runs, before=before, after=after, cr=None)
    try:
        cr = ops.compare(before, after)
    except (NotFoundError, ValueError) as exc:
        return _render(
            request,
            "compare.html",
            400,
            runs=runs,
            before=before,
            after=after,
            cr=None,
            error=str(exc),
        )
    return _render(
        request,
        "compare.html",
        runs=runs,
        before=before,
        after=after,
        cr=cr,
        figure=charts.compare(cr),
    )


@router.get("/ui/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, ops: Ops) -> HTMLResponse:
    series = ops.trend()
    builds: list[str] = []
    for pts in series.values():
        for p in pts:
            if p.build not in builds:
                builds.append(p.build)
    return _render(
        request, "dashboard.html", series=series, builds=builds, figure=charts.trend(series)
    )


@router.get("/ui/cases", response_class=HTMLResponse)
def cases_page(request: Request, ops: Ops, q: str = "", message: str = "") -> HTMLResponse:
    rows = ops.search_cases(q, top_k=50) if q else [(c, 0.0) for c in ops.list_cases()]
    return _render(request, "cases.html", rows=rows, q=q, message=message)


def _split(v: object) -> list[str]:
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


@router.post("/ui/cases/new", response_model=None)
async def cases_new(request: Request, ops: Ops) -> Response:
    f = await request.form()
    try:
        data: dict[str, object] = {
            "title": str(f.get("title", "")).strip(),
            "symptom": str(f.get("symptom", "")).strip(),
            "test_type": str(f.get("test_type", "RE")),
            "freq_hz_list": [float(x) * 1e6 for x in _split(f.get("freqs_mhz"))],
            "suspected_source": str(f.get("suspected_source", "")),
            "hypothesis": str(f.get("hypothesis", "")),
            "actions": str(f.get("actions", "")),
            "result_delta_db": float(str(f["result_delta_db"]))
            if f.get("result_delta_db")
            else None,
            "linked_run_ids": _split(f.get("linked_run_ids")),
            "tags": _split(f.get("tags")),
            "summary_zh": str(f.get("summary_zh", "")).strip(),
        }
        from emc_labops.api.schemas import CaseIn

        case = ops.create_case(CaseIn.model_validate(data).model_dump())
    except (ValueError, DuplicateRunError) as exc:
        return cases_page(request, ops, message=f"新增失敗：{exc}")
    return RedirectResponse(f"/ui/cases?message=已新增 {case.case_id}", status_code=303)


@router.get("/ui/ask", response_class=HTMLResponse)
def ask_page(request: Request, ops: Ops, q: str = "") -> HTMLResponse:
    answer = ops.ask(q) if q.strip() else None
    return _render(request, "ask.html", q=q, answer=answer)
