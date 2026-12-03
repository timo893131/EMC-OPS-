from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from emc_labops.db.models import Base, Case, MeasurementPoint, Run


def test_roundtrip() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        run = Run(
            run_id="X-1",
            product="Demo",
            build="EVT",
            test_type="RE",
            standard="CISPR 32",
            limit_class="B",
            distance_m=Decimal(3),
            date=dt.date(2026, 12, 1),
            source_filename="x.csv",
            source_sha256="0" * 64,
            importer="standard_csv",
            tool_version="0.1.0",
        )
        run.points.append(
            MeasurementPoint(
                frequency_hz=Decimal("30000000"),
                level=Decimal("31.25"),
                unit="dBuV/m",
                detector="PK",
                polarization="H",
            )
        )
        s.add(run)
        s.add(
            Case(
                case_id="CASE-1",
                title="t",
                symptom="s",
                freq_hz_list=[1e8],
                test_type="RE",
                suspected_source="clk",
                hypothesis="h",
                actions="a",
                tags=["x"],
            )
        )
        s.commit()
        got = s.scalars(select(Run)).one()
        assert got.points[0].level == Decimal("31.250")
        assert got.imported_at is not None
        assert s.scalars(select(Case)).one().tags == ["x"]
    engine.dispose()
