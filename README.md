# EMC LabOps

[![CI](https://github.com/timo893131/EMC-OPS-/actions/workflows/ci.yml/badge.svg)](https://github.com/timo893131/EMC-OPS-/actions/workflows/ci.yml)

**Problem.** In an EMC lab, scan results end up as instrument exports and screenshots. Engineers
compute margins by hand, re-derive "which clock is this peak?" every time, compare rework
before/after by overlaying pictures, and the lessons of past debugging live in people's heads.

**Solution.** EMC LabOps imports EMI scans, computes the margin to the applicable limit and a
verdict (`FAIL` / `NEEDS_QP` / `MARGINAL` / `PASS`), compares rework runs point by point,
lists clock-harmonic source candidates, and writes HTML / PDF / Excel reports with file
hashes for traceability. Past cases and debugging notes are searchable with cited answers
(RAG), and AI agents can query everything through a read-only MCP server. It is designed for
on-premises deployment: one `docker compose up`, no outbound network needed.

**All demo data is synthetic** (fictional products, generated spectra).

| Run detail: spectrum, limits, worst points, harmonic candidates | Rework verification report |
|---|---|
| ![Spectrum with limit lines and worst points](docs/img/spectrum.png) | ![Before/after compare report](docs/img/compare-report.png) |

Demo video (90 s, silent with captions): [`docs/media/demo.mp4`](docs/media/demo.mp4) ·
Q&A with citations: [`docs/img/ask.png`](docs/img/ask.png)

## Quick start (Docker)

```bash
git clone https://github.com/timo893131/EMC-OPS- emc-labops && cd emc-labops
docker compose up
```

Open <http://localhost:8000>. On first start the synthetic demo data (21 runs, 12 cases) is
generated and imported. API docs: <http://localhost:8000/docs>; health:
<http://localhost:8000/health>. PostgreSQL, the embedding model, the optional LLM and
restricted-network builds: [`docs/deploy.md`](docs/deploy.md).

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

## Quick start (from source)

Python ≥ 3.12. PDF reports need the Pango libraries (Debian/Ubuntu:
`sudo apt-get install libpango-1.0-0 libpangoft2-1.0-0 fonts-wqy-zenhei`).

```bash
python3 -m venv .venv && . .venv/bin/activate
make install            # pip install -e ".[dev,vectors,llm]"
make demo-data          # synthetic scans + cases -> data/demo/
make validate-limits
emc-labops analyze data/demo/runs/AUR-EVT-RE.csv
emc-labops compare data/demo/runs/AUR-EVT-RE.csv data/demo/runs/AUR-EVT-RE-R1.csv
emc-labops harmonics 336
make serve              # web service on http://127.0.0.1:8000 with demo data
make model              # optional: local embedding model (~230 MB) for hybrid retrieval
```

## Architecture

```mermaid
flowchart LR
    IN["Scan files + metadata"] --> IMP["importers<br/>validate · SHA-256"]
    LIM["limits/*.yaml"] --> CORE
    IMP --> CORE["core<br/>margin · verdict · compare · harmonics"]
    CORE --> SVC["services.LabOps"]
    SVC <--> DB[("DB<br/>SQLite / PostgreSQL")]
    KN["knowledge/ notes"] --> RAG["RAG<br/>BM25 ⊕ vectors, cited answers"]
    DB --> RAG
    SVC <--> RAG
    SVC --> API["REST API"]
    SVC --> WEB["Web pages"]
    SVC --> REP["Reports<br/>HTML · PDF · Excel"]
    SVC --> MCP["MCP server<br/>read-only tools"]
```

Every interface goes through one service layer, and every EMC rule lives in `core` (pure
functions on `Decimal`). Details: [`docs/architecture.md`](docs/architecture.md).

## Measured results

All numbers below were measured by the author and can be reproduced with the command in the
last column.

| What | Result | Reproduce |
|---|---|---|
| Import + analysis of a 10,009-point RE scan, full service path (parse, store in SQLite, evaluate) | **0.73 s** median of 5 on Python 3.13 (core parse 0.05 s + evaluate 0.50 s); **0.88 s** on Python 3.12 from a fresh clone | `make bench` |
| Tests | **161** passed (unit, API, golden reports, MCP over stdio, eval) | `make test` |
| Coverage | **96 %** overall, **99 %** for `emc_labops/core` | `make cov` |
| RAG Hit@3, **held-out test split** (30 questions) | **0.86** hybrid · **1.00** BM25-only | `make model && make eval` / `make eval-bm25` |
| RAG citation accuracy, test split | **0.84** hybrid · **0.94** BM25-only | `make eval` / `make eval-bm25` |
| Refusal on should-refuse questions, test split | **1.00** (8/8) in both modes | `make eval` |
| False refusals, test split | **0.14** hybrid (3/22) · **0.18** BM25-only (4/22) | `make eval` / `make eval-bm25` |
| Held-out **test3** split (24 questions, mostly English questions about the Chinese notes): Hit@3 / citation accuracy / false refusals | **0.90 / 0.85 / 0.20** hybrid · **1.00 / 0.83 / 0.40** BM25-only (before this round: 0.90 / 0.72 / 0.25 · 0.90 / 0.69 / 0.60) | `make eval` / `make eval-bm25` |

Bench machine: 4-vCPU cloud VM (Intel Xeon @ 2.30 GHz), run on 2026-12-04;
`make bench` prints the CPU and Python version with the timings, so run it on your own
hardware for comparable numbers. Without `make model`, `make eval` runs BM25-only and
reproduces the BM25 column. Eval runs use extractive answers (no LLM) and are written
to [`eval/results/`](eval/results/). CI (GitHub Actions) runs ruff, mypy, the tests with
coverage, the limit-table check, the offline (BM25-only) eval and a Docker build with a
health check on every push.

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
  PDF files anywhere under `knowledge/`) and every case in the case library. Note sections
  end with an `EN:` translation and cases can carry a Chinese `summary_zh`, so questions in
  either language find material written in the other.
* Retrieval: BM25 (CJK character bigrams + latin words) fused with dense vectors (Qdrant in
  embedded mode, local ONNX model `paraphrase-multilingual-MiniLM-L12-v2` via fastembed) by
  reciprocal rank fusion. The model is downloaded once with `make model`; without it the
  system runs **BM25-only** and says so in `/health` and in eval results.
* Every answer lists its citations (file § section, or case id). If no retrieved chunk passes
  the grounding threshold the answer is **「資料庫中找不到依據」**.
* Answers are extractive (quoted snippets) unless `llm_enabled: true` **and**
  `ANTHROPIC_API_KEY` is set in the environment; an LLM answer without a valid `[n]`
  citation is discarded in favour of the extractive one.

### Evaluation details

`make eval` runs `eval/questions.yaml` against a fresh database seeded with the demo data
and writes `eval/results/<date>.json`; `make eval-bm25` runs the same set with the
embedding model disabled. The 96 questions are split in four:

* **dev** (22: 17 answerable, 5 to refuse): seen while the retrieval was built; the two
  tuned parameters (`rag_max_cosine_gap`, `rag_min_secondary_coverage`) were chosen on this
  split only.
* **test** (30: 22 answerable, 8 to refuse, incl. EMC-adjacent topics the notes do not
  cover such as ESD, surge, MIL-STD-461): written and committed before the system was run
  on them, never used for tuning. **These are the headline numbers.**
* **test2** (20: 16 answerable, 4 to refuse): Chinese questions about the English-written
  cases, committed *before* the case summaries and run once after them. It was then used to
  diagnose the next round, so it is no longer held out.
* **test3** (24: 20 answerable, 4 to refuse): mostly English questions about the Chinese
  notes plus reworded Chinese case questions, committed before the second round below and
  run once before and once after it.

Extractive answers, results in this repository
([hybrid](eval/results/2026-12-05.json), [BM25-only](eval/results/2026-12-05-bm25.json)):

| Metric | Hybrid dev | Hybrid **test** | Hybrid test2 | Hybrid test3 | BM25 dev | BM25 **test** | BM25 test2 | BM25 test3 |
|---|---|---|---|---|---|---|---|---|
| Hit@3 (an expected source in the top 3) | 0.94 | **0.86** | 1.00 | 0.90 | 1.00 | **1.00** | 1.00 | 1.00 |
| Citation accuracy (share of citations that are expected sources) | 0.91 | **0.84** | 0.81 | 0.85 | 0.94 | **0.94** | 0.96 | 0.83 |
| Refusal rate on should-refuse questions | 1.00 | **1.00** | 0.75 | 0.75 | 1.00 | **1.00** | 0.75 | 1.00 |
| False refusals on answerable questions | 0.00 | **0.14** | 0.00 | 0.20 | 0.00 | **0.18** | 0.25 | 0.40 |

* The relative cutoff (secondary citations must be within 0.10 cosine of the best hit) raised
  hybrid citation accuracy on dev from 0.72 to 0.93; on the held-out test split it raised it
  from 0.71 to 0.77, a smaller gain, as expected for a parameter chosen on dev.
* Cross-lingual fix: cases have an optional Chinese summary (`summary_zh`) that is indexed
  with the case; the demo cases' summaries are translations of each case. On test2 (written
  before the fix) Hit@3 went 0.94 → 1.00 hybrid and 0.75 → 1.00 BM25-only; citation accuracy
  0.54 → 0.67 hybrid and 0.50 → 0.94 BM25-only; false refusals 0.19 → 0.13 hybrid and
  0.88 → 0.44 BM25-only. Chinese case questions in the test split improved too (numbers above
  include the fix).
* Second round (citations and English questions): in hybrid mode a secondary citation must
  also cover 30 % of the question's terms (`rag_min_secondary_coverage`, chosen on dev: dense
  similarity alone is high between any two EMC texts), and every note section ends with an
  `EN:` line translating it. On test3 citation accuracy went 0.72 → 0.85 hybrid and
  0.69 → 0.83 BM25-only, and false refusals 0.25 → 0.20 and 0.60 → 0.40. Costs: two Chinese
  questions about Chinese material dropped out of the hybrid top 3 (dev q15, test t03), so
  hybrid Hit@3 fell 1.00 → 0.94 on dev and 0.91 → 0.86 on test; hybrid test citation accuracy
  rose 0.80 → 0.84.
* Remaining weaknesses: reciprocal rank fusion lets a dense match outrank a much better
  lexical match (dev q15); English questions still get some false refusals (test3 0.20 hybrid,
  0.40 BM25-only); and one should-refuse question in each of test2 and test3 is answered from
  a loosely related note.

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

Example: asked *"Did the AUR rework fix the radiated emission failure, and where did the
48 MHz peak come from?"*, an agent calls `compare_runs` and `find_harmonic_sources`. These are
the real responses (trimmed) from the demo data:

```json
{
  "before_verdict": "FAIL",
  "after_verdict": "MARGINAL",
  "before_min_margin_db": -3.7,
  "after_min_margin_db": 2.57,
  "worst_margin_change_db": 6.27,
  "summary": "Worst margin -3.70 dB -> +2.57 dB; verdict FAIL -> MARGINAL; 0 new / 2 disappeared peak(s)"
}
```

```json
["≈ USB2 PLL ref (48 MHz) × 1, error 0.055 MHz (candidate)"]
```

The tests drive the same server with the MCP Python SDK client, both in-process and as a
stdio subprocess (`tests/unit/test_mcp.py`).

Design choices are logged in [`docs/decisions.md`](docs/decisions.md).

## Limitations and disclaimers

* **Synthetic data.** Demo scans and cases are generated by `scripts/generate_demo_data.py`
  for fictional products; no real product or company data is included.
* **Limit tables need checking.** The files in `limits/` are reference values transcribed
  from public secondary sources; each file says so. **Verify against a legally obtained copy
  of the official standard** before relying on a verdict.
* **Harmonic sources are guesses.** Candidates are frequency matches (`f ≈ n × f0`), not proof;
  confirm with a near-field probe or by changing the clock.
* **Corrections are not modelled.** Antenna factors and cable loss are assumed to be already
  applied (a `correction_db` field is reserved).
* **No user accounts.** Put the service behind your reverse proxy or SSO for multi-user use.
* **RAG is only as good as its notes.** The evaluation set is small and written by the
  author; treat the scores as a regression check, not a benchmark.
* Knowledge notes are written for this project from general EMC engineering knowledge; no
  application note or standard text is copied.
