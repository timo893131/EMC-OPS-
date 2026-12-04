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
| 2026-12-03 | REST API at the spec paths (`/runs`, `/compare`, `/cases`…); HTML pages under `/ui/...` (list page at `/`) | Spec paths for API and pages would otherwise collide (`/runs/{id}`, `/compare`). |
| 2026-12-03 | Plain Jinja2 forms + Plotly; no HTMX | Spec allows "簡單前端"; avoids a CDN dependency. plotly.js is served from the Python package at `/static/plotly.min.js`, so pages work offline. |
| 2026-12-03 | PDF via WeasyPrint; report charts are static matplotlib SVG | WeasyPrint needs no browser; JS charts cannot render into PDF. SVG keeps the HTML report self-contained. |
| 2026-12-03 | Golden tests render reports with `chart=False` and a fixed timestamp; the chart is checked separately | SVG bytes vary with the matplotlib version; table/metadata content is what must not regress. |
| 2026-12-03 | Verdict and worst margin stored on `runs` at import (`summary_*`), recomputed if guard band changes | List and trend pages would otherwise re-analyse every run (~0.5 s each). |
| 2026-12-03 | Migrations applied by the app on start (`alembic upgrade head` programmatically) | One-command deploy; `alembic.ini` kept for autogenerate during development. |
| 2026-12-03 | Clock entries may set `test_types` (e.g. DC-DC switching: CE only) | Avoids "400 kHz × 120" style hints on radiated scans. |
| 2026-12-03 | Upload: basename only, extension whitelist, size limit; files are parsed in memory and never written to disk | Covers path traversal and executable uploads with the smallest surface. |
| 2026-12-03 | `requirements.lock` generated with `uv pip compile --extra postgres` for Python 3.12 | Reproducible Docker builds; PostgreSQL driver included so switching DB needs only an env var. |
| 2026-12-03 | Docker base image is an ARG (`PYTHON_IMAGE`, default `python:3.12-slim`) | Lets restricted networks build from a registry mirror without editing the Dockerfile. |
| 2026-12-04 | Vector store: **Qdrant** (embedded local mode, in-memory) rather than Chroma | Runs inside the app process with no server; pairs with fastembed (ONNX, no PyTorch), keeping the image and the offline install small. The index (~40 chunks) is rebuilt in milliseconds on first query and after a case is added, so nothing is persisted. |
| 2026-12-04 | Embedding model `paraphrase-multilingual-MiniLM-L12-v2` (quantised ONNX), downloaded once by `make model` into `models/` (git-ignored, mounted read-only in Docker) | Small (~230 MB), runs on CPU, multilingual so Chinese questions can match English cases. Not baked into the image or the repo. |
| 2026-12-04 | Without the model files retrieval runs BM25-only; `/health` and eval results report `mode: bm25 / hybrid` | Core features must work offline with nothing extra installed; reported numbers must say which mode produced them. |
| 2026-12-04 | BM25 implemented in-house; CJK text indexed as character bigrams, latin text as lower-case words with a short English stop list | No tokenizer dependency (jieba etc.); bigrams are the standard dictionary-free approach for Chinese. |
| 2026-12-04 | Hybrid ranking by reciprocal rank fusion (k = 60) of the BM25 and vector rankings | Scores of the two retrievers are not comparable; RRF needs no tuning. |
| 2026-12-04 | Refusal threshold on an absolute signal, not on the RRF score: a hit grounds an answer if its query coverage ≥ 0.5 or its cosine ≥ 0.55 | RRF scores are rank-based and say nothing about relevance. Coverage = IDF-weighted share of query units found in the chunk, where a unit is a latin word or a CJK character (covered if a bigram containing it occurs). Counting characters stops word-boundary bigrams (後如) from diluting coverage; function characters (的, 嗎, 如何…) are ignored. |
| 2026-12-04 | Answers are extractive by default; an optional Claude answer (`llm_enabled` + `ANTHROPIC_API_KEY`, model `claude-opus-5-5` overridable by `EMC_LABOPS_LLM_MODEL`) is accepted only if it contains a valid `[n]` citation | Enforces "always cite" mechanically; any API error or refusal falls back to the extractive answer. |
| 2026-12-04 | Eval metrics: Hit@3 = expected source in top-3 retrieval; citation accuracy = mean share of cited sources that are expected (answered questions only); refusal rate on should-refuse questions, plus false-refusal rate on answerable ones | One reading of the spec's three metrics that is computable without human grading. Eval runs with LLM off so it is deterministic and free. |
| 2026-12-04 | MCP server uses the official Python SDK v2 (`MCPServer`, stdio); tools reuse the REST response schemas and carry `readOnlyHint` | Same JSON as the API; expected errors (unknown run, mismatched tables) are returned to the client as tool errors with their message. |
| 2026-12-04 | `qdrant-client`/`fastembed` (`vectors`) and `anthropic` (`llm`) are optional extras; `mcp` and `pypdf` are core | BM25, MCP and PDF ingestion have no heavy dependencies; the Docker lock includes all extras. |
| 2026-12-04 | Grounding thresholds (coverage 0.5, cosine 0.55) kept after the first hybrid eval, although it cites related-but-wrong cases (citation accuracy 0.72 vs 0.93 BM25-only) | The 22-question set is small and written by the author; tuning to it would overfit. Both modes are published (`make eval`, `make eval-bm25`). |
