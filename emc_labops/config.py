"""Settings from config.yaml, overridable by EMC_LABOPS_* environment variables."""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from emc_labops.core.harmonics import Clock

DEFAULT_CONFIG = Path(os.environ.get("EMC_LABOPS_CONFIG", "config.yaml"))


class Settings(BaseModel):
    guard_band_db: Decimal = Decimal("3")
    limits_dir: Path = Path("limits")
    database_url: str = "sqlite:///data/emc_labops.db"
    llm_enabled: bool = False
    top_n: int = 10
    peak_min_spacing_hz: Decimal = Decimal("1e6")
    harmonic_max_order: int = 200
    clocks: list[Clock] = Field(default_factory=list)


_ENV = {
    "EMC_LABOPS_GUARD_BAND_DB": "guard_band_db",
    "EMC_LABOPS_LIMITS_DIR": "limits_dir",
    "EMC_LABOPS_DATABASE_URL": "database_url",
    "EMC_LABOPS_LLM_ENABLED": "llm_enabled",
}


def load_settings(path: Path | None = None) -> Settings:
    p = path or DEFAULT_CONFIG
    data: dict[str, object] = {}
    if p.exists():
        with p.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    for env, key in _ENV.items():
        if os.environ.get(env):
            data[key] = os.environ[env]
    return Settings.model_validate(data)
