"""Importer registry.

Add a new format by writing a class that satisfies :class:`Importer` and
registering it with :func:`register`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from emc_labops.core.types import Point
from emc_labops.importers.base import Importer, ImportValidationError, RowError
from emc_labops.importers.sim_instrument import SimInstrumentImporter
from emc_labops.importers.standard_csv import StandardCsvImporter

__all__ = [
    "ImportResult",
    "ImportValidationError",
    "Importer",
    "RowError",
    "get_importer",
    "import_bytes",
    "import_file",
    "register",
    "registry",
]

_REGISTRY: dict[str, Importer] = {}


def register(importer: Importer) -> Importer:
    _REGISTRY[importer.name] = importer
    return importer


def registry() -> dict[str, Importer]:
    return dict(_REGISTRY)


def get_importer(name: str) -> Importer:
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise LookupError(f"unknown importer {name!r}; have {sorted(_REGISTRY)}") from exc


register(StandardCsvImporter())
register(SimInstrumentImporter())


@dataclass(frozen=True)
class ImportResult:
    points: list[Point]
    importer: str
    sha256: str
    filename: str


def detect(filename: str, text: str) -> Importer:
    head = text[:4096]
    ext = Path(filename).suffix.lower()
    for imp in _REGISTRY.values():
        if ext in imp.extensions and imp.sniff(head):
            return imp
    for imp in _REGISTRY.values():
        if imp.sniff(head):
            return imp
    by_ext = [imp for imp in _REGISTRY.values() if ext in imp.extensions]
    if len(by_ext) == 1:  # let the importer report precise column errors
        return by_ext[0]
    raise ImportValidationError([RowError(1, "*", "unrecognised file format")])


def import_bytes(filename: str, data: bytes, importer: str | None = None) -> ImportResult:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ImportValidationError([RowError(0, "*", f"not UTF-8 text: {exc}")]) from exc
    imp = get_importer(importer) if importer else detect(filename, text)
    points = imp.parse(text)
    return ImportResult(points, imp.name, hashlib.sha256(data).hexdigest(), Path(filename).name)


def import_file(path: str | Path, importer: str | None = None) -> ImportResult:
    p = Path(path)
    return import_bytes(p.name, p.read_bytes(), importer)
