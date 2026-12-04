from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from emc_labops.api.deps import get_labops
from emc_labops.api.schemas import AskIn, AskOut, CaseHit, CaseIn, CaseOut, CitationOut
from emc_labops.services import LabOps

router = APIRouter(tags=["cases"])
Ops = Annotated[LabOps, Depends(get_labops)]


@router.post("/cases", response_model=CaseOut, status_code=201)
def create_case(ops: Ops, case: CaseIn) -> CaseOut:
    return CaseOut.of(ops.create_case(case.model_dump()))


@router.get("/cases", response_model=list[CaseOut])
def list_cases(ops: Ops) -> list[CaseOut]:
    return [CaseOut.of(c) for c in ops.list_cases()]


@router.get("/cases/search", response_model=list[CaseHit])
def search_cases(
    ops: Ops,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    top_k: Annotated[int, Query(ge=1, le=50)] = 5,
) -> list[CaseHit]:
    return [CaseHit(case=CaseOut.of(c), score=s) for c, s in ops.search_cases(q, top_k)]


@router.post("/ask", response_model=AskOut, tags=["rag"])
def ask(ops: Ops, body: AskIn) -> AskOut:
    """Answer from the knowledge base with citations, or refuse ("資料庫中找不到依據")."""
    a = ops.ask(body.question, top_k=body.top_k)
    return AskOut(
        question=a.question,
        answer=a.answer,
        refused=a.refused,
        citations=[CitationOut(**asdict(c)) for c in a.citations],
        mode=a.mode,
        generator=a.generator,
    )
