"""Importer plugin interface and shared validation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import ClassVar, Protocol

from emc_labops.core.types import Detector, Point, Unit

F_MIN_HZ = Decimal("9e3")
F_MAX_HZ = Decimal("40e9")
LEVEL_MIN = Decimal("-50")
LEVEL_MAX = Decimal("200")
MAX_ERRORS = 50


@dataclass(frozen=True)
class RowError:
    row: int  # 1-based line number in the source file
    column: str
    reason: str

    def __str__(self) -> str:
        return f"row {self.row}, column '{self.column}': {self.reason}"


class ImportValidationError(ValueError):
    def __init__(self, errors: Sequence[RowError]):
        self.errors = list(errors)
        head = "; ".join(str(e) for e in self.errors[:5])
        more = f" (+{len(self.errors) - 5} more)" if len(self.errors) > 5 else ""
        super().__init__(f"{len(self.errors)} validation error(s): {head}{more}")


class Importer(Protocol):
    name: ClassVar[str]
    extensions: ClassVar[tuple[str, ...]]

    def sniff(self, head: str) -> bool:
        """Return True if the first few KB of text look like this format."""
        ...

    def parse(self, text: str) -> list[Point]:
        """Parse and validate; raise ImportValidationError listing every bad row."""
        ...


class ErrorCollector:
    def __init__(self) -> None:
        self.errors: list[RowError] = []

    def add(self, row: int, column: str, reason: str) -> None:
        if len(self.errors) < MAX_ERRORS:
            self.errors.append(RowError(row, column, reason))

    def raise_if_any(self) -> None:
        if self.errors:
            raise ImportValidationError(self.errors)


def parse_decimal(
    raw: str, row: int, column: str, errs: ErrorCollector, *, required: bool = True
) -> Decimal | None:
    raw = raw.strip()
    if raw == "":
        if required:
            errs.add(row, column, "missing value")
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        errs.add(row, column, f"not a number: {raw!r}")
        return None
    if not value.is_finite():
        errs.add(row, column, f"not a finite number: {raw!r}")
        return None
    return value


def parse_enum[E](
    enum: Callable[[str], E], raw: str, row: int, column: str, errs: ErrorCollector
) -> E | None:
    try:
        return enum(raw.strip())
    except ValueError:
        errs.add(row, column, f"unsupported value {raw.strip()!r}")
        return None


def validate_points(points: Sequence[tuple[int, Point]], errs: ErrorCollector) -> None:
    """Cross-row checks: ranges, single unit, strictly increasing frequency per trace."""
    units: set[Unit] = set()
    last_f: dict[tuple[Detector, str], Decimal] = {}
    for row, p in points:
        if not (F_MIN_HZ <= p.frequency_hz <= F_MAX_HZ):
            errs.add(row, "frequency_hz", f"out of range [{F_MIN_HZ}, {F_MAX_HZ}] Hz")
        if not (LEVEL_MIN <= p.level <= LEVEL_MAX):
            errs.add(row, "level", f"out of range [{LEVEL_MIN}, {LEVEL_MAX}]")
        if p.height_cm is not None and not (0 <= p.height_cm <= 1000):
            errs.add(row, "height_cm", "out of range [0, 1000]")
        if p.azimuth_deg is not None and not (0 <= p.azimuth_deg <= 360):
            errs.add(row, "azimuth_deg", "out of range [0, 360]")
        if p.rbw_hz is not None and p.rbw_hz <= 0:
            errs.add(row, "rbw_hz", "must be > 0")
        if units and p.unit not in units:
            errs.add(row, "unit", f"inconsistent unit {p.unit} (file uses {next(iter(units))})")
        units.add(p.unit)
        prev = last_f.get(p.trace_key)
        if prev is not None and p.frequency_hz <= prev:
            errs.add(
                row,
                "frequency_hz",
                f"frequency must increase within trace {p.detector}/{p.polarization or '-'}",
            )
        last_f[p.trace_key] = p.frequency_hz
    if not points:
        errs.add(0, "*", "file contains no data rows")
