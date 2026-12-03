"""Domain types shared by the analysis core."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum


class Detector(StrEnum):
    PK = "PK"
    QP = "QP"
    AV = "AV"


class Unit(StrEnum):
    DBUV = "dBuV"
    DBUV_M = "dBuV/m"


class TestType(StrEnum):
    RE = "RE"
    CE = "CE"


class Verdict(StrEnum):
    PASS = "PASS"
    MARGINAL = "MARGINAL"
    NEEDS_QP = "NEEDS_QP"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class Point:
    """One measured value. Levels are already corrected (correction_db applied)."""

    frequency_hz: Decimal
    level: Decimal
    unit: Unit
    detector: Detector
    polarization: str = ""
    height_cm: Decimal | None = None
    azimuth_deg: Decimal | None = None
    rbw_hz: Decimal | None = None
    correction_db: Decimal | None = None  # reserved; demo data is already corrected

    @property
    def trace_key(self) -> tuple[Detector, str]:
        return (self.detector, self.polarization)


Q2 = Decimal("0.01")


def round_db(value: Decimal) -> Decimal:
    """Round a dB value for reporting: 0.01 dB, ROUND_HALF_UP."""
    return value.quantize(Q2, rounding=ROUND_HALF_UP)


def to_decimal(value: object) -> Decimal:
    """Convert int/float/str to Decimal without binary float artefacts."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(repr(value))
    return Decimal(str(value))
