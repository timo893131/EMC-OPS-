"""Pydantic response / request schemas for the REST API."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, Field

from emc_labops.core.harmonics import HarmonicCandidate
from emc_labops.core.margin import MarginEntry
from emc_labops.core.types import round_db
from emc_labops.db.models import Case, Run


def db(v: Decimal | None) -> float | None:
    return None if v is None else float(round_db(v))


class RunOut(BaseModel):
    run_id: str
    product: str
    build: str
    test_type: str
    standard: str
    limit_class: str
    distance_m: float | None
    date: dt.date
    notes: str
    parent_run_id: str | None
    source_filename: str
    source_sha256: str
    importer: str
    tool_version: str
    imported_at: dt.datetime | None

    @classmethod
    def of(cls, r: Run) -> RunOut:
        return cls(
            run_id=r.run_id,
            product=r.product,
            build=r.build,
            test_type=r.test_type,
            standard=r.standard,
            limit_class=r.limit_class,
            distance_m=None if r.distance_m is None else float(r.distance_m),
            date=r.date,
            notes=r.notes,
            parent_run_id=r.parent_run_id,
            source_filename=r.source_filename,
            source_sha256=r.source_sha256,
            importer=r.importer,
            tool_version=r.tool_version,
            imported_at=r.imported_at,
        )


class MarginOut(BaseModel):
    frequency_hz: float
    detector: str
    polarization: str
    level: float
    limit_detector: str
    limit: float
    margin_db: float
    kind: str = Field(description="'final' or 'pk_screen' (PK peak vs QP/AV limit, no final)")

    @classmethod
    def of(cls, e: MarginEntry) -> MarginOut:
        return cls(
            frequency_hz=float(e.frequency_hz),
            detector=e.point.detector.value,
            polarization=e.point.polarization,
            level=float(e.point.level),
            limit_detector=e.limit_detector.value,
            limit=float(round_db(e.limit_db)),
            margin_db=float(e.margin_rounded),
            kind=e.kind.value,
        )


class LimitTableOut(BaseModel):
    key: str
    name: str
    source: str
    verify_notice: str


class AnalysisOut(BaseModel):
    run_id: str
    verdict: str
    guard_band_db: float
    min_margin_db: float | None
    limit_table: LimitTableOut
    points: int
    worst: list[MarginOut]
    failures: int
    needs_final_measurement: list[MarginOut]


class CandidateOut(BaseModel):
    clock: str
    f0_hz: float
    order: int
    expected_hz: float
    error_hz: float
    tolerance_hz: float
    odd: bool
    description: str

    @classmethod
    def of(cls, c: HarmonicCandidate) -> CandidateOut:
        return cls(
            clock=c.clock,
            f0_hz=float(c.f0_hz),
            order=c.order,
            expected_hz=float(c.expected_hz),
            error_hz=float(c.error_hz),
            tolerance_hz=float(c.tolerance_hz),
            odd=c.odd,
            description=c.describe(),
        )


class HarmonicHintOut(BaseModel):
    frequency_hz: float
    margin_db: float | None
    candidates: list[CandidateOut]


class HarmonicsOut(BaseModel):
    run_id: str
    speculative: bool = True
    note: str = "Candidates only (推測): verify with near-field probing or by disabling the clock."
    hints: list[HarmonicHintOut]


class DeltaOut(BaseModel):
    frequency_hz: float
    detector: str
    polarization: str
    before: float
    after: float
    delta_db: float


class CompareOut(BaseModel):
    before_id: str
    after_id: str
    before_verdict: str
    after_verdict: str
    before_min_margin_db: float | None
    after_min_margin_db: float | None
    worst_margin_change_db: float | None
    summary: str
    aligned_points: int
    new_peaks: list[MarginOut]
    disappeared_peaks: list[MarginOut]
    deltas: list[DeltaOut] | None = None


class CaseIn(BaseModel):
    case_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,32}$")
    title: str = Field(min_length=1, max_length=200)
    symptom: str = Field(min_length=1)
    freq_hz_list: list[float] = Field(default_factory=list)
    test_type: str = Field(pattern=r"^(RE|CE)$")
    suspected_source: str = ""
    hypothesis: str = ""
    actions: str = ""
    result_delta_db: float | None = None
    linked_run_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    summary_zh: str = Field(default="", max_length=2000)


class CaseOut(CaseIn):
    case_id: str  # type: ignore[assignment]
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, c: Case) -> CaseOut:
        return cls(
            case_id=c.case_id,
            title=c.title,
            symptom=c.symptom,
            freq_hz_list=c.freq_hz_list,
            test_type=c.test_type,
            suspected_source=c.suspected_source,
            hypothesis=c.hypothesis,
            actions=c.actions,
            result_delta_db=None if c.result_delta_db is None else float(c.result_delta_db),
            linked_run_ids=c.linked_run_ids,
            tags=c.tags,
            summary_zh=c.summary_zh or "",
            created_at=c.created_at,
        )


class CaseHit(BaseModel):
    case: CaseOut
    score: float


class TrendPointOut(BaseModel):
    run_id: str
    build: str
    date: dt.date
    min_margin_db: float | None
    verdict: str


class TrendSeriesOut(BaseModel):
    product: str
    test_type: str
    points: list[TrendPointOut]


class RowErrorOut(BaseModel):
    row: int
    column: str
    reason: str


class ErrorOut(BaseModel):
    detail: str
    errors: list[RowErrorOut] = Field(default_factory=list)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)


class CitationOut(BaseModel):
    n: int
    source: str
    kind: str
    title: str
    section: str
    snippet: str
    coverage: float
    cosine: float | None


class AskOut(BaseModel):
    question: str
    answer: str
    refused: bool
    citations: list[CitationOut]
    mode: str
    generator: str
