from __future__ import annotations

from pathlib import Path

import pytest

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
