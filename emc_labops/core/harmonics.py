"""Harmonic source *hints*: which known clock could produce a given frequency.

Results are candidates only (推測) and must be presented as such.

For each clock with fundamental ``f0`` we look for integer ``n`` with
``|f - n*f0| <= tol`` where ``tol = max(RBW, measurement resolution, SSC spread)``
and the SSC spread at harmonic ``n`` is ``n * f0 * ssc_ppm * 1e-6``.

Ranking (lexicographic): lower order ``n`` first, then smaller error, then odd
harmonics before even ones (square-wave clocks are odd-dominant).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from pydantic import BaseModel, ConfigDict, Field

from emc_labops.core.types import TestType, to_decimal

PPM = Decimal("1e-6")


class Clock(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)
    f0_hz: Decimal = Field(gt=0)
    ssc_ppm: Decimal = Field(default=Decimal(0), ge=0)
    # which test types this clock is a plausible source for (e.g. DC-DC switching: CE only)
    test_types: tuple[TestType, ...] = (TestType.RE, TestType.CE)


@dataclass(frozen=True, slots=True)
class HarmonicCandidate:
    clock: str
    f0_hz: Decimal
    order: int
    expected_hz: Decimal
    error_hz: Decimal
    tolerance_hz: Decimal

    @property
    def odd(self) -> bool:
        return self.order % 2 == 1

    def describe(self) -> str:
        return (
            f"≈ {self.clock} ({self.f0_hz / Decimal(1_000_000):g} MHz) × {self.order}, "
            f"error {self.error_hz / Decimal(1_000_000):.3f} MHz (candidate)"
        )


def find_harmonic_sources(
    f_hz: Decimal | float | int,
    clocks: Iterable[Clock],
    *,
    rbw_hz: Decimal | float | int | None = None,
    resolution_hz: Decimal | float | int | None = None,
    max_order: int = 200,
) -> list[HarmonicCandidate]:
    f = to_decimal(f_hz)
    if f <= 0:
        raise ValueError("frequency must be positive")
    base_tol = max(
        to_decimal(rbw_hz) if rbw_hz is not None else Decimal(0),
        to_decimal(resolution_hz) if resolution_hz is not None else Decimal(0),
    )
    out: list[HarmonicCandidate] = []
    for clk in clocks:
        ratio = f / clk.f0_hz
        lo = int(ratio.to_integral_value(rounding=ROUND_FLOOR))
        hi = int(ratio.to_integral_value(rounding=ROUND_CEILING))
        for n in sorted({lo, hi}):
            if n < 1 or n > max_order:
                continue
            expected = clk.f0_hz * n
            ssc = expected * clk.ssc_ppm * PPM
            tol = max(base_tol, ssc)
            err = abs(f - expected)
            if err <= tol:
                out.append(HarmonicCandidate(clk.name, clk.f0_hz, n, expected, err, tol))
    out.sort(key=lambda c: (c.order, c.error_hz, not c.odd, c.clock))
    return out
