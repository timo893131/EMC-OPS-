"""MCP server exposing EMC LabOps as read-only tools (stdio transport).

Every tool only reads: none of them imports runs, writes cases or changes
settings. Run with ``emc-labops mcp`` (or ``python -m emc_labops.mcp_server``)
and register that command in an MCP client such as Claude Desktop.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from emc_labops.api.routes_compare import compare_out
from emc_labops.api.routes_runs import analysis_out, harmonics_out
from emc_labops.api.schemas import CaseOut, RunOut
from emc_labops.services import LabOps, NotFoundError

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

INSTRUCTIONS = (
    "EMC LabOps: EMI test runs (radiated RE / conducted CE scans), margin to limit, "
    "verdicts (PASS, MARGINAL, NEEDS_QP, FAIL), before/after comparison, clock-harmonic "
    "source hints and past debugging cases. All tools are read-only. Margin = limit - "
    "measured (negative means over the limit). Limit tables must be checked against the "
    "official standard; harmonic hints are candidates, not proof."
)

TOOL_NAMES = (
    "list_runs",
    "get_worst_margins",
    "compare_runs",
    "find_harmonic_sources",
    "search_cases",
)


def _user_errors[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Report bad input (unknown run, mismatched tables…) to the client verbatim."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except (NotFoundError, ValueError) as e:
            raise ToolError(str(e)) from e

    return wrapper


def build_server(ops: LabOps) -> MCPServer:
    server: MCPServer = MCPServer("emc-labops", instructions=INSTRUCTIONS)

    @server.tool(annotations=READ_ONLY)
    @_user_errors
    def list_runs(product: str | None = None, test_type: str | None = None) -> dict[str, Any]:
        """List test runs, optionally filtered by product and test type ("RE" or "CE").

        Each run has its verdict and worst margin (dB) at the configured guard band.
        """
        runs = ops.list_runs(product=product, test_type=test_type.upper() if test_type else None)
        return {"runs": [RunOut.of(r).model_dump(mode="json") for r in runs]}

    @server.tool(annotations=READ_ONLY)
    @_user_errors
    def get_worst_margins(run_id: str, top_n: int = 10) -> dict[str, Any]:
        """Verdict and the top-N worst margin points of a run (frequency, detector, margin)."""
        ra = ops.analysis(run_id, top_n=max(1, min(top_n, 100)))
        return analysis_out(ra).model_dump(mode="json")

    @server.tool(annotations=READ_ONLY)
    @_user_errors
    def compare_runs(before_id: str, after_id: str) -> dict[str, Any]:
        """Compare two runs of the same test (e.g. before/after a rework).

        Returns both verdicts, the change in worst margin, a one-line summary and
        peaks that appeared or disappeared.
        """
        return compare_out(ops.compare(before_id, after_id)).model_dump(mode="json")

    @server.tool(annotations=READ_ONLY)
    @_user_errors
    def find_harmonic_sources(run_id: str, freq_hz: float) -> dict[str, Any]:
        """Candidate clock sources whose harmonic n*f0 matches freq_hz (speculative hints)."""
        if freq_hz <= 0:
            raise ValueError("freq_hz must be positive")
        hints = ops.harmonics(run_id, Decimal(str(freq_hz)))
        return harmonics_out(run_id, hints).model_dump(mode="json")

    @server.tool(annotations=READ_ONLY)
    @_user_errors
    def search_cases(query: str, top_k: int = 5) -> dict[str, Any]:
        """Search past EMC debugging cases (symptom, suspected source, actions, result).

        An empty list means no case in the database matches; do not invent one.
        """
        hits = ops.search_cases(query, top_k=max(1, min(top_k, 20)))
        return {
            "query": query,
            "hits": [
                {"score": score, "case": CaseOut.of(c).model_dump(mode="json")} for c, score in hits
            ],
        }

    return server


def main(demo_dir: Path = Path("data/demo")) -> None:
    from emc_labops.config import load_settings
    from emc_labops.logging_setup import setup_logging

    settings = load_settings()
    setup_logging(settings.log_json)  # logs go to stderr; stdout carries the protocol
    ops = LabOps(settings)
    ops.init(demo_dir)  # seeds only when seed_demo is set and the DB is empty
    build_server(ops).run("stdio")


if __name__ == "__main__":
    main()
