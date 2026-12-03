"""Standard CSV format.

Required columns: frequency_hz, level, unit, detector, polarization, height_cm, azimuth_deg
Optional columns: rbw_hz, correction_db
Frequencies must increase strictly within each (detector, polarization) trace.
"""

from __future__ import annotations

import csv
import io
from typing import ClassVar

from emc_labops.core.types import Detector, Point, Unit
from emc_labops.importers.base import (
    ErrorCollector,
    parse_decimal,
    parse_enum,
    validate_points,
)

REQUIRED = (
    "frequency_hz",
    "level",
    "unit",
    "detector",
    "polarization",
    "height_cm",
    "azimuth_deg",
)
OPTIONAL = ("rbw_hz", "correction_db")
POLARIZATIONS = {"", "H", "V", "L1", "L2", "L3", "N"}


class StandardCsvImporter:
    name: ClassVar[str] = "standard_csv"
    extensions: ClassVar[tuple[str, ...]] = (".csv",)

    def sniff(self, head: str) -> bool:
        first = head.lstrip("﻿").splitlines()[0] if head else ""
        cols = {c.strip() for c in first.split(",")}
        return set(REQUIRED) <= cols

    def parse(self, text: str) -> list[Point]:
        errs = ErrorCollector()
        reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
        header = [c.strip() for c in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            errs.add(1, ",".join(missing), "missing required column(s)")
            errs.raise_if_any()
        unknown = [c for c in header if c not in REQUIRED + OPTIONAL]
        if unknown:
            errs.add(1, ",".join(unknown), "unknown column(s)")

        rows: list[tuple[int, Point]] = []
        for i, raw in enumerate(reader, start=2):
            rec = {k.strip(): (v or "") for k, v in raw.items() if k is not None}
            if None in raw:
                errs.add(i, "*", "too many fields")
                continue
            f = parse_decimal(rec["frequency_hz"], i, "frequency_hz", errs)
            lvl = parse_decimal(rec["level"], i, "level", errs)
            unit = parse_enum(Unit, rec["unit"], i, "unit", errs)
            det = parse_enum(Detector, rec["detector"], i, "detector", errs)
            pol = rec["polarization"].strip()
            if pol not in POLARIZATIONS:
                errs.add(i, "polarization", f"unsupported value {pol!r}")
            h = parse_decimal(rec["height_cm"], i, "height_cm", errs, required=False)
            az = parse_decimal(rec["azimuth_deg"], i, "azimuth_deg", errs, required=False)
            rbw = parse_decimal(rec.get("rbw_hz", ""), i, "rbw_hz", errs, required=False)
            corr = parse_decimal(
                rec.get("correction_db", ""), i, "correction_db", errs, required=False
            )
            if f is None or lvl is None or unit is None or det is None:
                continue
            rows.append((i, Point(f, lvl, unit, det, pol, h, az, rbw, corr)))
        validate_points(rows, errs)
        errs.raise_if_any()
        return [p for _, p in rows]
