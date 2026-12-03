"""Repository functions: the only place that knows the ORM <-> core mapping."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from emc_labops import __version__
from emc_labops.core.meta import RunMeta
from emc_labops.core.types import Detector, Point, Unit
from emc_labops.db.models import Case, MeasurementPoint, Run
from emc_labops.importers import ImportResult

Q3 = Decimal("0.001")


class DuplicateRunError(ValueError):
    pass


def _q(v: Decimal | None, places: Decimal = Q3) -> Decimal | None:
    return None if v is None else Decimal(v).quantize(places)


def save_run(s: Session, meta: RunMeta, imp: ImportResult) -> Run:
    if s.scalar(select(Run.id).where(Run.run_id == meta.run_id)) is not None:
        raise DuplicateRunError(f"run_id {meta.run_id!r} already exists")
    run = Run(
        run_id=meta.run_id,
        product=meta.product,
        build=meta.build,
        test_type=meta.test_type.value,
        standard=meta.standard,
        limit_class=meta.limit_class,
        distance_m=meta.distance_m,
        date=meta.date,
        notes=meta.notes,
        parent_run_id=meta.parent_run_id,
        source_filename=imp.filename,
        source_sha256=imp.sha256,
        importer=imp.importer,
        tool_version=__version__,
    )
    s.add(run)
    s.flush()
    rows = [
        {
            "run_pk": run.id,
            "frequency_hz": p.frequency_hz,
            "level": p.level,
            "unit": p.unit.value,
            "detector": p.detector.value,
            "polarization": p.polarization,
            "height_cm": p.height_cm,
            "azimuth_deg": p.azimuth_deg,
            "rbw_hz": p.rbw_hz,
            "correction_db": p.correction_db,
        }
        for p in imp.points
    ]
    if rows:
        s.execute(insert(MeasurementPoint), rows)
    run.points_count = len(rows)
    s.commit()
    return run


def set_summary(
    s: Session, run_id: str, verdict: str, min_margin_db: Decimal | None, guard_band_db: Decimal
) -> None:
    run = get_run(s, run_id)
    if run is None:
        return
    run.summary_verdict = verdict
    run.summary_min_margin_db = None if min_margin_db is None else min_margin_db.quantize(Q3)
    run.summary_guard_band_db = guard_band_db
    s.commit()


def get_run(s: Session, run_id: str) -> Run | None:
    return s.scalar(select(Run).where(Run.run_id == run_id))


def list_runs(
    s: Session, *, product: str | None = None, test_type: str | None = None
) -> Sequence[Run]:
    q = select(Run).order_by(Run.product, Run.date, Run.run_id)
    if product:
        q = q.where(Run.product == product)
    if test_type:
        q = q.where(Run.test_type == test_type.upper())
    return s.scalars(q).all()


def count_runs(s: Session) -> int:
    return int(s.scalar(select(func.count(Run.id))) or 0)


def load_points(s: Session, run: Run) -> list[Point]:
    cols = (
        MeasurementPoint.frequency_hz,
        MeasurementPoint.level,
        MeasurementPoint.unit,
        MeasurementPoint.detector,
        MeasurementPoint.polarization,
        MeasurementPoint.height_cm,
        MeasurementPoint.azimuth_deg,
        MeasurementPoint.rbw_hz,
        MeasurementPoint.correction_db,
    )
    res = s.execute(
        select(*cols).where(MeasurementPoint.run_pk == run.id).order_by(MeasurementPoint.id)
    )
    one = Decimal("0.1")
    return [
        Point(
            frequency_hz=_freq(f),
            level=Decimal(lv).quantize(Q3),
            unit=Unit(u),
            detector=Detector(d),
            polarization=pol or "",
            height_cm=_q(h, one),
            azimuth_deg=_q(az, one),
            rbw_hz=_q(rbw, one),
            correction_db=_q(corr),
        )
        for f, lv, u, d, pol, h, az, rbw, corr in res
    ]


def _freq(f: object) -> Decimal:
    d = Decimal(str(f)).quantize(Decimal("0.1"))
    return d.to_integral_value() if d == d.to_integral_value() else d


# ---- cases --------------------------------------------------------------------------


def next_case_id(s: Session) -> str:
    n = int(s.scalar(select(func.count(Case.id))) or 0) + 1
    while s.scalar(select(Case.id).where(Case.case_id == f"CASE-{n:03d}")) is not None:
        n += 1
    return f"CASE-{n:03d}"


def save_case(s: Session, data: dict[str, object]) -> Case:
    data = dict(data)
    if not data.get("case_id"):
        data["case_id"] = next_case_id(s)
    if s.scalar(select(Case.id).where(Case.case_id == data["case_id"])) is not None:
        raise DuplicateRunError(f"case_id {data['case_id']!r} already exists")
    case = Case(**data)
    s.add(case)
    s.commit()
    return case


def list_cases(s: Session) -> Sequence[Case]:
    return s.scalars(select(Case).order_by(Case.case_id)).all()


def get_case(s: Session, case_id: str) -> Case | None:
    return s.scalar(select(Case).where(Case.case_id == case_id))
