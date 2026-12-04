"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from emc_labops import __version__
from emc_labops.api import routes_cases, routes_compare, routes_runs, routes_system
from emc_labops.config import Settings, load_settings
from emc_labops.db.repo import DuplicateRunError
from emc_labops.importers import ImportValidationError
from emc_labops.logging_setup import setup_logging
from emc_labops.services import LabOps, NotFoundError
from emc_labops.web import pages

log = logging.getLogger("emc_labops.http")


def create_app(settings: Settings | None = None, *, demo_dir: Path | None = None) -> FastAPI:
    settings = settings or load_settings()
    setup_logging(settings.log_json)
    labops = LabOps(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        labops.init(demo_dir)
        yield

    app = FastAPI(
        title="EMC LabOps",
        version=__version__,
        description="EMI scan import, margin & verdict, before/after compare, harmonic source "
        "candidates, reports. Demo data is synthetic; limit tables must be verified against "
        "the official standards.",
        lifespan=lifespan,
    )
    app.state.labops = labops

    @app.middleware("http")
    async def access_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        t0 = time.perf_counter()
        response = await call_next(request)
        if not request.url.path.startswith("/static"):
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - t0) * 1000, 1),
                },
            )
        return response

    @app.exception_handler(ImportValidationError)
    async def _import_err(_: Request, exc: ImportValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": "import validation failed",
                "errors": [
                    {"row": e.row, "column": e.column, "reason": e.reason} for e in exc.errors
                ],
            },
        )

    @app.exception_handler(NotFoundError)
    async def _nf(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DuplicateRunError)
    async def _dup(_: Request, exc: DuplicateRunError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def _bad(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    # REST API at the paths named in the spec; HTML pages live under /ui (and "/").
    app.include_router(routes_system.router)
    app.include_router(routes_runs.router)
    app.include_router(routes_compare.router)
    app.include_router(routes_cases.router)
    app.include_router(pages.router)
    app.mount(
        "/static",
        StaticFiles(directory=str(Path(pages.__file__).with_name("static"))),
        name="static",
    )
    return app
