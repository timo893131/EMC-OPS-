from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from emc_labops.api.app import create_app
from emc_labops.config import load_settings


@pytest.fixture(scope="session")
def client(
    demo_dir: Path, tmp_path_factory: pytest.TempPathFactory, root: Path
) -> Iterator[TestClient]:
    db = tmp_path_factory.mktemp("db") / "api.db"
    settings = load_settings(root / "config.yaml").model_copy(
        update={
            "database_url": f"sqlite:///{db}",
            "seed_demo": True,
            "limits_dir": root / "limits",
            "log_json": True,
            "max_upload_mb": 1,
        }
    )
    app = create_app(settings, demo_dir=demo_dir)
    with TestClient(app) as c:
        yield c
    app.state.labops.db.engine.dispose()


@pytest.fixture()
def empty_client(tmp_path: Path, root: Path) -> Iterator[TestClient]:
    settings = load_settings(root / "config.yaml").model_copy(
        update={
            "database_url": f"sqlite:///{tmp_path / 'e.db'}",
            "seed_demo": False,
            "limits_dir": root / "limits",
        }
    )
    app = create_app(settings)
    with TestClient(app) as c:
        yield c
    app.state.labops.db.engine.dispose()
