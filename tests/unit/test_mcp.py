from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import anyio
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from emc_labops.mcp_server import TOOL_NAMES, build_server


def _json(result: Any) -> Any:
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


def test_tools_are_listed_and_read_only(ops) -> None:  # type: ignore[no-untyped-def]
    async def go() -> None:
        async with Client(build_server(ops)) as c:
            tools = (await c.list_tools()).tools
            assert sorted(t.name for t in tools) == sorted(TOOL_NAMES)
            for t in tools:
                assert t.annotations.read_only_hint is True
                assert t.annotations.destructive_hint is False
                assert t.description

    anyio.run(go)


def test_tool_calls(ops) -> None:  # type: ignore[no-untyped-def]
    async def go() -> None:
        async with Client(build_server(ops)) as c:
            runs = _json(await c.call_tool("list_runs", {"test_type": "re"}))["runs"]
            assert runs and all(r["test_type"] == "RE" for r in runs)
            ids = {r["run_id"] for r in runs}
            assert {"AUR-EVT-RE", "AUR-EVT-RE-R1"} <= ids

            worst = _json(
                await c.call_tool("get_worst_margins", {"run_id": "AUR-EVT-RE", "top_n": 3})
            )
            assert worst["verdict"] in {"FAIL", "NEEDS_QP", "MARGINAL", "PASS"}
            assert len(worst["worst"]) == 3 and "verify_notice" in worst["limit_table"]

            cmp = _json(
                await c.call_tool(
                    "compare_runs", {"before_id": "AUR-EVT-RE", "after_id": "AUR-EVT-RE-R1"}
                )
            )
            assert cmp["summary"] and cmp["worst_margin_change_db"] is not None

            harm = _json(
                await c.call_tool(
                    "find_harmonic_sources", {"run_id": "AUR-EVT-RE", "freq_hz": 336e6}
                )
            )
            names = [x["clock"] for x in harm["hints"][0]["candidates"]]
            assert "USB2 PLL ref" in names

            found = _json(await c.call_tool("search_cases", {"query": "PFC switching harmonics"}))
            assert found["hits"][0]["case"]["case_id"] == "CASE-006"
            none = _json(await c.call_tool("search_cases", {"query": "chocolate cake"}))
            assert none["hits"] == []

            bad = await c.call_tool("get_worst_margins", {"run_id": "NOPE"})
            assert bad.is_error and "not found" in bad.content[0].text
            bad = await c.call_tool("find_harmonic_sources", {"run_id": "AUR-EVT-RE", "freq_hz": 0})
            assert bad.is_error

    anyio.run(go)


def test_stdio_server_process(root: Path, demo_dir: Path, tmp_path: Path) -> None:
    """The real entry point (`emc-labops mcp`) speaks MCP over stdio."""
    env = {
        **os.environ,
        "EMC_LABOPS_DATABASE_URL": f"sqlite:///{tmp_path / 'mcp.db'}",
        "EMC_LABOPS_SEED_DEMO": "true",
        "EMC_LABOPS_EMBEDDING_MODEL_DIR": str(tmp_path / "no-model"),
    }
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "emc_labops.cli", "mcp", "--root", str(root), "--demo-dir", str(demo_dir)],
        env=env,
    )

    async def go() -> None:
        async with Client(params) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert names == set(TOOL_NAMES)
            runs = _json(await c.call_tool("list_runs", {}))["runs"]
            assert len(runs) >= 12

    anyio.run(go)
