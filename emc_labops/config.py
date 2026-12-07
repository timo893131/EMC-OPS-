"""Settings from config.yaml, overridable by EMC_LABOPS_* environment variables."""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
from typing import Literal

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
    peak_min_spacing_hz: Decimal = Decimal(0)
    peak_min_spacing_rel: Decimal = Decimal("0.005")
    harmonic_max_order: int = 200
    clocks: list[Clock] = Field(default_factory=list)
    max_upload_mb: int = 20
    seed_demo: bool = False
    log_json: bool = True
    knowledge_dir: Path = Path("knowledge")
    embedding_model_dir: Path | None = Path("models/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q")
    rag_min_coverage: float = 0.5
    rag_min_cosine: float = 0.55
    rag_max_cosine_gap: float | None = 0.1
    rag_min_secondary_coverage: float | None = 0.3
    rag_require_named_standards: bool = True
    rag_fusion: Literal["rrf", "convex", "lexical", "dense"] = "convex"
    rag_rrf_k: int = 60
    rag_rrf_lexical_weight: float = 1.0
    rag_fusion_alpha: float = 0.6


_ENV = {
    "EMC_LABOPS_GUARD_BAND_DB": "guard_band_db",
    "EMC_LABOPS_LIMITS_DIR": "limits_dir",
    "EMC_LABOPS_DATABASE_URL": "database_url",
    "EMC_LABOPS_LLM_ENABLED": "llm_enabled",
    "EMC_LABOPS_MAX_UPLOAD_MB": "max_upload_mb",
    "EMC_LABOPS_SEED_DEMO": "seed_demo",
    "EMC_LABOPS_LOG_JSON": "log_json",
    "EMC_LABOPS_KNOWLEDGE_DIR": "knowledge_dir",
    "EMC_LABOPS_EMBEDDING_MODEL_DIR": "embedding_model_dir",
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
