"""Simulated instrument export ("SIM-EMI ASCII").

This is a self-made, simplified *simulation* of the semicolon-delimited ASCII
trace export that many spectrum analysers / EMI receivers offer (a header of
``key;value;`` lines followed by ``frequency;level;`` rows).  It does not
reproduce any vendor's proprietary specification.  Layout::

    Type;SIM-EMI-RX;
    Version;1.0;
    Unit;dBuV/m;
    Trace;1;
    Detector;PK;
    Polarization;H;
    RBW;120000;Hz
    Values;3;
    30000000;31.20;
    30250000;30.95;
    30500000;31.40;
    Trace;2;
    ...

Each ``Trace`` block may override Detector / Polarization / RBW.  ``Values;N;``
announces N data rows.
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar

from emc_labops.core.types import Detector, Point, Unit
from emc_labops.importers.base import (
    ErrorCollector,
    parse_decimal,
    parse_enum,
    validate_points,
)


class SimInstrumentImporter:
    name: ClassVar[str] = "sim_instrument"
    extensions: ClassVar[tuple[str, ...]] = (".dat", ".txt", ".asc")

    def sniff(self, head: str) -> bool:
        return head.lstrip("﻿").startswith("Type;SIM-EMI")

    def parse(self, text: str) -> list[Point]:
        errs = ErrorCollector()
        unit: Unit | None = None
        det: Detector | None = None
        pol = ""
        rbw: Decimal | None = None
        remaining = 0
        rows: list[tuple[int, Point]] = []
        for i, line in enumerate(text.lstrip("﻿").splitlines(), start=1):
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split(";")]
            if remaining > 0:
                remaining -= 1
                if len(parts) < 2:
                    errs.add(i, "frequency;level", "expected 'frequency;level;'")
                    continue
                f = parse_decimal(parts[0], i, "frequency", errs)
                lvl = parse_decimal(parts[1], i, "level", errs)
                if f is None or lvl is None:
                    continue
                if unit is None or det is None:
                    errs.add(i, "Unit/Detector", "data row before Unit and Detector header")
                    continue
                rows.append((i, Point(f, lvl, unit, det, pol, None, None, rbw)))
                continue
            key = parts[0]
            val = parts[1] if len(parts) > 1 else ""
            if key == "Unit":
                unit = parse_enum(Unit, val, i, "Unit", errs)
            elif key == "Detector":
                det = parse_enum(Detector, val, i, "Detector", errs)
            elif key == "Polarization":
                pol = val
            elif key == "RBW":
                rbw = parse_decimal(val, i, "RBW", errs)
            elif key == "Values":
                n = parse_decimal(val, i, "Values", errs)
                remaining = int(n) if n is not None and n >= 0 else 0
            elif key in {"Type", "Version", "Date", "Trace", "Comment"}:
                pass
            else:
                errs.add(i, key, "unknown header key")
        if remaining:
            errs.add(0, "Values", f"file ended {remaining} row(s) early")
        validate_points(rows, errs)
        errs.raise_if_any()
        return [p for _, p in rows]
