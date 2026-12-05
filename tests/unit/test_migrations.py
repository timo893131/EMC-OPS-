from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa

from emc_labops.db.session import upgrade


def test_migrations_add_case_summary_zh(tmp_path: Path) -> None:
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    upgrade(engine)
    cols = {c["name"]: c for c in sa.inspect(engine).get_columns("cases")}
    assert "summary_zh" in cols and not cols["summary_zh"]["nullable"]
    with engine.connect() as conn:
        assert conn.execute(sa.text("select version_num from alembic_version")).scalar() == "0002"
    engine.dispose()
