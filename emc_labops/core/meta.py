"""Run metadata (the YAML that accompanies a scan file)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from emc_labops.core.types import TestType


class RunMeta(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    run_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    product: str = Field(min_length=1, max_length=64)
    build: str = Field(min_length=1, max_length=32)
    test_type: TestType
    standard: str
    limit_class: str = Field(alias="class")
    distance_m: Decimal | None = None
    date: dt.date
    notes: str = ""
    parent_run_id: str | None = None


def load_meta(path: str | Path) -> RunMeta:
    with Path(path).open(encoding="utf-8") as fh:
        return RunMeta.model_validate(yaml.safe_load(fh))
