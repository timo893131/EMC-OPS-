# Decisions log

One line per decision where the spec left room. Newest at the bottom.

| Date | Decision | Reason |
|---|---|---|
| 2026-12-03 | Packaging via `pyproject.toml` + setuptools; `uv` optional | Works with plain `pip install -e .[dev]` and with `uv` alike. |
| 2026-12-03 | Limit tables validated with a Pydantic model (`LimitTable`) instead of JSON Schema | Same model is used at runtime, so schema and code cannot drift. |
| 2026-12-03 | Added `fcc15_classB_ce.yaml` and `distance_m: null` for CE | The FCC demo product also needs a conducted table; distance is meaningless for CE. |
| 2026-12-03 | CISPR 32 10 m table covers 30–1000 MHz only | CISPR 32 specifies >1 GHz at 3 m; use the 3 m table above 1 GHz. |
| 2026-12-03 | Standard CSV accepts optional `rbw_hz` and `correction_db` columns | Compare/harmonic tolerances need RBW; `correction_db` is reserved (spec §12) and *not* applied — levels are assumed already corrected. |
| 2026-12-03 | A CSV holds PK prescan traces and QP/AV final readings; frequency must strictly increase per (detector, polarization) trace | Mirrors a real "prescan + finals" result file and keeps validation simple. |
| 2026-12-03 | Simulated instrument format "SIM-EMI ASCII" (semicolon key/value header + `freq;level;` rows) | Self-made simulation of the common semicolon ASCII trace export style; no vendor spec copied. |
| 2026-12-03 | Levels stored as `Numeric(9,3)` in DB | Decimal round-trip at 1 mdB, far below instrument resolution; SQLite stores as text-compatible numeric. |
| 2026-12-03 | Demo data: per-product level trims and same harmonic structure across builds | Gives a reproducible mix of FAIL / NEEDS_QP / MARGINAL / PASS and monotone EVT→DVT→PVT trends. |
