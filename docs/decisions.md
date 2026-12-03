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
| 2026-12-03 | PK prescan is screened against QP/AV limits only at PK *local maxima*, and a final reading "covers" a peak within `max(RBW, 0.5 % f)` | Screening every skirt point of an SSC-widened peak would flag NEEDS_QP even when the peak's final reading exists. |
| 2026-12-03 | `NEEDS_QP` also covers "PK above AV limit without AV reading" (CE and >1 GHz RE) | Same situation in practice (a final measurement is missing); the entry records which detector is needed. |
| 2026-12-03 | Verdict priority FAIL > NEEDS_QP > MARGINAL > PASS; PK vs PK limit (>1 GHz) counts as a final reading | A real exceedance dominates; a missing final reading blocks MARGINAL/PASS claims. |
| 2026-12-03 | MARGINAL uses the smallest margin over finals *and* unresolved PK screen entries | PK ≥ QP/AV, so an unresolved PK margin is a conservative estimate. |
| 2026-12-03 | Worst-N list: dense PK traces contribute local minima of margin; QP/AV finals all count; greedy suppression within `max(min_spacing_hz, 0.5 % f)` across traces | Avoids listing ten points of the same peak, while keeping every final reading eligible. |
| 2026-12-03 | Compare alignment tolerance `max(larger RBW, 0.1 % f)` per (detector, polarization) trace; new/disappeared peaks use worst-list entries within 6 dB of the limit and a 0.5 % window | Spec default for point alignment; peaks drift more than sweep points between scans. |
| 2026-12-03 | Harmonic tolerance is symmetric `max(RBW, resolution, n·f0·ssc_ppm·1e-6)`; candidates n ∈ {floor, ceil}(f/f0), capped by `harmonic_max_order` (200) | Simplest testable reading of the spec; covers down- and centre-spread without modelling SSC profile. |
| 2026-12-03 | Decimal arithmetic in core; numpy only in the demo generator | Spec requires Decimal; 10k points still analyse in ~0.5 s. |
