# EMC LabOps

Test-data platform for an EMC lab, designed for on-premises deployment: import EMI scans,
compute margins and PASS / MARGINAL / NEEDS_QP / FAIL, compare before/after rework, suggest
clock-harmonic source candidates, produce reports, answer debugging questions from notes and
past cases with citations (RAG), and expose read-only tools to AI assistants over MCP.

> **Status:** M0 (skeleton), M1 (analysis core + CLI), M2 (web service, reports, Docker) and
> M3 (case library, RAG, evaluation, MCP server) done. **All demo data is synthetic**
> (fictional products, generated spectra). Core features work offline without any API key.

## Quick start (Docker)

```bash
docker compose up
```

Open <http://localhost:8000>. On first start the synthetic demo data (21 runs, 12 cases) is
generated and imported. API docs: <http://localhost:8000/docs>. Deployment details, PostgreSQL
and restricted-network builds: [`docs/deploy.md`](docs/deploy.md).

| Page | Path |
|---|---|
| Run list (verdict, worst margin) | `/` |
| Upload | `/ui/upload` |
| Run detail: spectrum + limits + exceedances, worst N, harmonic hints, report downloads | `/ui/runs/{id}` |
| Before/after compare with Δ dB | `/ui/compare` |
| Worst-margin trend by build | `/ui/dashboard` |
| Case library / Q&A with citations | `/ui/cases`, `/ui/ask` |

REST API: `POST /runs`, `GET /runs`, `GET /runs/{id}`, `GET /runs/{id}/analysis`,
`GET /compare?before=&after=`, `GET /runs/{id}/harmonics`, `POST /cases`,
`GET /cases/search?q=`, `POST /ask`, `GET /trend`, `GET /health`; reports at
`/runs/{id}/report.html|report.pdf|peaks.xlsx` and `/compare/report.html|report.pdf`.

## Quick start (CLI / development)

```bash
pip install -e ".[dev]"
make demo-data          # writes data/demo/runs/*.csv|yaml and data/demo/cases.yaml
make validate-limits
emc-labops analyze data/demo/runs/AUR-EVT-RE.csv
emc-labops compare data/demo/runs/AUR-EVT-RE.csv data/demo/runs/AUR-EVT-RE-R1.csv
emc-labops harmonics 336
emc-labops ask "展頻時脈對 QP 讀值的影響"   # answer with citations (needs EMC_LABOPS_SEED_DEMO=true once)
make eval               # RAG evaluation -> eval/results/<date>.json
make mcp                # read-only MCP server on stdio
make check              # ruff + mypy (core) + pytest
make cov                # coverage
make bench              # import + analysis timing of a ~10k-point scan
make serve              # web service on http://127.0.0.1:8000 with demo data
```

## Rules in one place

* `margin_db = limit − measured` (Decimal; reports round to 0.01 dB, ROUND_HALF_UP).
* At a limit segment boundary the **stricter (lower)** limit applies; `interp: log` is linear
  in log10(f).
* Verdict: `FAIL` (a final QP/AV/PK reading over its limit) > `NEEDS_QP` (a PK peak over a
  QP/AV limit with no final reading) > `MARGINAL` (min margin < guard band, default 3 dB) >
  `PASS`.
* Harmonic sources are **candidates only** (推測).

## Knowledge base and RAG

* Sources: self-written debugging notes in `knowledge/notes/` (add your own Markdown, text or
  PDF files anywhere under `knowledge/`) and every case in the case library.
* Retrieval: BM25 (CJK character bigrams + latin words) fused with dense vectors (Qdrant in
  embedded mode, local ONNX model `paraphrase-multilingual-MiniLM-L12-v2` via fastembed) by
  reciprocal rank fusion. The model is downloaded once with `make model`; without it the
  system runs **BM25-only** and says so in `/health` and in eval results.
* Every answer lists its citations (file § section, or case id). If no retrieved chunk passes
  the grounding threshold the answer is **「資料庫中找不到依據」**.
* Answers are extractive (quoted snippets) unless `llm_enabled: true` **and**
  `ANTHROPIC_API_KEY` is set in the environment; an LLM answer without a valid `[n]`
  citation is discarded in favour of the extractive one.

### Evaluation

`make eval` runs `eval/questions.yaml` (22 questions written for this project: 17 answerable,
5 that must be refused) against a fresh database seeded with the demo data and writes
`eval/results/<date>.json` (`make eval-bm25` runs the same set with the embedding model
disabled). Results in this repository, extractive answers, thresholds unchanged between runs:

| Metric | Hybrid ([`2026-12-04.json`](eval/results/2026-12-04.json)) | BM25-only ([`2026-12-04-bm25.json`](eval/results/2026-12-04-bm25.json)) |
|---|---|---|
| Hit@3 (an expected source in the top 3) | 1.00 | 1.00 |
| Citation accuracy (share of citations that are expected sources) | 0.72 | 0.93 |
| Refusal rate on should-refuse questions | 1.00 | 1.00 |
| False refusals on answerable questions | 0.00 | 0.12 (2/17) |

Vectors fix the two false refusals (Chinese questions about English-only cases) but cite
more loosely related chunks: related-but-wrong cases reach cosine 0.55–0.67, just above the
0.55 grounding threshold, while off-topic questions stay ≤ 0.34. The threshold was set before
these runs and has not been tuned to this question set.

The set is small and written by the author, so treat the numbers as a regression check,
not a benchmark.

## MCP server

`emc-labops mcp` serves these tools over stdio; **all are read-only** (annotated
`readOnlyHint`): `list_runs(product?, test_type?)`, `get_worst_margins(run_id, top_n)`,
`compare_runs(before_id, after_id)`, `find_harmonic_sources(run_id, freq_hz)`,
`search_cases(query, top_k)`.

Claude Desktop (`claude_desktop_config.json`), with the project checked out at
`/path/to/emc-labops` and installed into its virtualenv:

```json
{
  "mcpServers": {
    "emc-labops": {
      "command": "/path/to/emc-labops/.venv/bin/emc-labops",
      "args": ["mcp", "--root", "/path/to/emc-labops"],
      "env": { "EMC_LABOPS_SEED_DEMO": "true" }
    }
  }
}
```

Then ask, for example: "Which demo runs fail, and what changed after the AUR rework?"
The tests drive the same server with the MCP Python SDK client, both in-process and as a
stdio subprocess (`tests/unit/test_mcp.py`).

Design choices are logged in [`docs/decisions.md`](docs/decisions.md).

## Disclaimers

* Limit tables in `limits/` are reference values transcribed from public secondary sources;
  each file says so. **Verify against a legally obtained copy of the official standard.**
* Demo data is generated by `scripts/generate_demo_data.py`; no real product data is included.
* Knowledge notes are written for this project from general EMC engineering knowledge; no
  application note or standard text is copied.
