from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from emc_labops.services import LabOps

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from emc_labops import demo as generate_demo_data

    out = tmp_path_factory.mktemp("demo")
    generate_demo_data.generate(out)
    return out


@pytest.fixture(scope="session")
def ops(demo_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[LabOps]:
    """Service layer on a seeded throw-away DB; BM25-only so results are deterministic."""
    from emc_labops.config import load_settings
    from emc_labops.services import LabOps

    db = tmp_path_factory.mktemp("opsdb") / "ops.db"
    settings = load_settings(ROOT / "config.yaml").model_copy(
        update={
            "database_url": f"sqlite:///{db}",
            "seed_demo": True,
            "limits_dir": ROOT / "limits",
            "knowledge_dir": ROOT / "knowledge",
            "embedding_model_dir": None,
            "llm_enabled": False,
        }
    )
    o = LabOps(settings)
    o.init(demo_dir)
    yield o
    o.db.engine.dispose()
