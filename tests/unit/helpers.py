from __future__ import annotations

from decimal import Decimal

from emc_labops.core.limits import LimitTable
from emc_labops.core.types import Detector, Point, Unit


def pt(
    f_mhz: float | str,
    level: float | str,
    det: str = "QP",
    pol: str = "H",
    unit: Unit = Unit.DBUV_M,
    rbw: float | None = 120e3,
) -> Point:
    return Point(
        frequency_hz=Decimal(str(f_mhz)) * Decimal(1_000_000),
        level=Decimal(str(level)),
        unit=unit,
        detector=Detector(det),
        polarization=pol,
        rbw_hz=None if rbw is None else Decimal(str(rbw)),
    )


def re_table() -> LimitTable:
    """30-230 MHz QP 40, 230-1000 QP 47, 1-6 GHz AV 50 / PK 70."""
    return LimitTable.model_validate(
        {
            "name": "test RE",
            "standard": "TEST",
            "class": "B",
            "test_type": "RE",
            "distance_m": 3,
            "unit": "dBuV/m",
            "source": "unit test",
            "verify_notice": "test",
            "segments": [
                {
                    "f_start_hz": 30e6,
                    "f_end_hz": 230e6,
                    "level_start": 40,
                    "level_end": 40,
                    "interp": "flat",
                    "detector": "QP",
                },
                {
                    "f_start_hz": 230e6,
                    "f_end_hz": 1e9,
                    "level_start": 47,
                    "level_end": 47,
                    "interp": "flat",
                    "detector": "QP",
                },
                {
                    "f_start_hz": 1e9,
                    "f_end_hz": 6e9,
                    "level_start": 50,
                    "level_end": 50,
                    "interp": "flat",
                    "detector": "AV",
                },
                {
                    "f_start_hz": 1e9,
                    "f_end_hz": 6e9,
                    "level_start": 70,
                    "level_end": 70,
                    "interp": "flat",
                    "detector": "PK",
                },
            ],
        }
    )
