"""Limit tables: schema, loading and evaluation.

Rules
-----
* ``interp: flat`` -> constant level (``level_start`` must equal ``level_end``).
* ``interp: log``  -> linear interpolation on a log10(frequency) axis.
* A frequency on a segment boundary takes the **stricter (lower)** limit of all
  segments of the same detector that contain it (both ends are inclusive).
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from emc_labops.core.types import Detector, TestType, Unit, to_decimal


class LimitSegment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    f_start_hz: Decimal = Field(gt=0)
    f_end_hz: Decimal = Field(gt=0)
    level_start: Decimal
    level_end: Decimal
    interp: Literal["flat", "log"]
    detector: Detector

    @model_validator(mode="after")
    def _check(self) -> LimitSegment:
        if self.f_end_hz <= self.f_start_hz:
            raise ValueError("f_end_hz must be greater than f_start_hz")
        if self.interp == "flat" and self.level_start != self.level_end:
            raise ValueError("flat segment requires level_start == level_end")
        return self

    def contains(self, f: Decimal) -> bool:
        return self.f_start_hz <= f <= self.f_end_hz

    def level_at(self, f: Decimal) -> Decimal:
        if self.interp == "flat" or f == self.f_start_hz:
            return self.level_start
        if f == self.f_end_hz:
            return self.level_end
        ratio = (f / self.f_start_hz).log10() / (self.f_end_hz / self.f_start_hz).log10()
        return self.level_start + (self.level_end - self.level_start) * ratio


class LimitTable(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    standard: str
    limit_class: str = Field(alias="class")
    test_type: TestType
    distance_m: Decimal | None = None
    unit: Unit
    source: str = Field(min_length=1)
    verify_notice: str = Field(min_length=1)
    segments: tuple[LimitSegment, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_overlap(self) -> LimitTable:
        by_det: dict[Detector, list[LimitSegment]] = {}
        for seg in self.segments:
            by_det.setdefault(seg.detector, []).append(seg)
        for det, segs in by_det.items():
            segs.sort(key=lambda s: s.f_start_hz)
            for a, b in zip(segs, segs[1:], strict=False):
                if b.f_start_hz < a.f_end_hz:
                    raise ValueError(f"overlapping {det} segments at {b.f_start_hz} Hz")
        return self

    @property
    def detectors(self) -> frozenset[Detector]:
        return frozenset(s.detector for s in self.segments)

    def limit_at(self, f: Decimal | float | int, detector: Detector) -> Decimal | None:
        """Limit at frequency ``f`` for ``detector``; None if outside the table."""
        fd = to_decimal(f)
        values = [
            s.level_at(fd) for s in self.segments if s.detector == detector and s.contains(fd)
        ]
        return min(values) if values else None

    @property
    def f_min_hz(self) -> Decimal:
        return min(s.f_start_hz for s in self.segments)

    @property
    def f_max_hz(self) -> Decimal:
        return max(s.f_end_hz for s in self.segments)


def _parse_yaml(path: Path) -> object:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_limit_table(path: str | Path) -> LimitTable:
    return LimitTable.model_validate(_parse_yaml(Path(path)))


def load_limit_dir(directory: str | Path) -> dict[str, LimitTable]:
    """Load every ``*.yaml`` in a directory, keyed by file stem."""
    return {p.stem: load_limit_table(p) for p in sorted(Path(directory).glob("*.yaml"))}


def select_table(
    tables: Iterable[LimitTable],
    *,
    standard: str,
    limit_class: str,
    test_type: TestType | str,
    distance_m: Decimal | float | int | None = None,
) -> LimitTable:
    """Pick the table matching run metadata (distance ignored for CE)."""
    tt = TestType(test_type)
    dist = None if distance_m is None else to_decimal(distance_m)
    norm = standard.replace(" ", "").lower()
    for t in tables:
        if t.standard.replace(" ", "").lower() != norm:
            continue
        if t.limit_class.lower() != limit_class.lower() or t.test_type != tt:
            continue
        if tt is TestType.RE and dist is not None and t.distance_m != dist:
            continue
        return t
    raise LookupError(
        f"no limit table for standard={standard} class={limit_class} "
        f"test_type={tt} distance_m={distance_m}"
    )
