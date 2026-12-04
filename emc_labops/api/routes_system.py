from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from emc_labops.api.deps import get_labops
from emc_labops.api.schemas import TrendPointOut, TrendSeriesOut, db
from emc_labops.services import LabOps

router = APIRouter(tags=["system"])
Ops = Annotated[LabOps, Depends(get_labops)]


@router.get("/health")
def health(ops: Ops) -> JSONResponse:
    h = ops.health()
    return JSONResponse(h, status_code=200 if h["status"] == "ok" else 503)


@router.get("/trend", response_model=list[TrendSeriesOut])
def trend(ops: Ops, product: str | None = None) -> list[TrendSeriesOut]:
    return [
        TrendSeriesOut(
            product=p,
            test_type=t,
            points=[
                TrendPointOut(
                    run_id=x.run_id,
                    build=x.build,
                    date=x.date,
                    min_margin_db=db(x.min_margin_db),
                    verdict=x.verdict.value,
                )
                for x in pts
            ],
        )
        for (p, t), pts in ops.trend(product).items()
    ]
