"""SQLAlchemy ORM models.

Levels are stored as Numeric(9, 3) and read back as Decimal.  SQLite has no
native decimal type, so values round-trip through text with 3 decimals, which is
well below instrument resolution.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    product: Mapped[str] = mapped_column(String(64), index=True)
    build: Mapped[str] = mapped_column(String(32))
    test_type: Mapped[str] = mapped_column(String(2), index=True)
    standard: Mapped[str] = mapped_column(String(64))
    limit_class: Mapped[str] = mapped_column(String(8))
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    date: Mapped[dt.date] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")
    parent_run_id: Mapped[str | None] = mapped_column(String(64))
    # traceability
    source_filename: Mapped[str] = mapped_column(String(255))
    source_sha256: Mapped[str] = mapped_column(String(64))
    importer: Mapped[str] = mapped_column(String(32))
    tool_version: Mapped[str] = mapped_column(String(32))
    imported_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # analysis summary cached at import time (valid for summary_guard_band_db)
    summary_verdict: Mapped[str | None] = mapped_column(String(16))
    summary_min_margin_db: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    summary_guard_band_db: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    points_count: Mapped[int] = mapped_column(default=0)

    points: Mapped[list[MeasurementPoint]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="MeasurementPoint.id"
    )


class MeasurementPoint(Base):
    __tablename__ = "points"
    __table_args__ = (Index("ix_points_run_freq", "run_pk", "frequency_hz"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_pk: Mapped[int] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    frequency_hz: Mapped[Decimal] = mapped_column(Numeric(15, 1))
    level: Mapped[Decimal] = mapped_column(Numeric(9, 3))
    unit: Mapped[str] = mapped_column(String(8))
    detector: Mapped[str] = mapped_column(String(2))
    polarization: Mapped[str] = mapped_column(String(4), default="")
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(7, 1))
    azimuth_deg: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    rbw_hz: Mapped[Decimal | None] = mapped_column(Numeric(12, 1))
    correction_db: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))

    run: Mapped[Run] = relationship(back_populates="points")


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("case_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    symptom: Mapped[str] = mapped_column(Text)
    freq_hz_list: Mapped[list[float]] = mapped_column(JSON, default=list)
    test_type: Mapped[str] = mapped_column(String(2))
    suspected_source: Mapped[str] = mapped_column(String(200))
    hypothesis: Mapped[str] = mapped_column(Text)
    actions: Mapped[str] = mapped_column(Text)
    result_delta_db: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    linked_run_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Optional Chinese summary, indexed with the case so Chinese questions find it
    summary_zh: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
