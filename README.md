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

### Highlights

* **Domain logic you can audit.** Every EMC rule — margin, verdict, limit interpolation
  and harmonic matching — is a pure function on `Decimal` in `emc_labops/core`, with
  99 % test coverage; reports carry SHA-256 hashes of their source files.
* **RAG that refuses instead of guessing.** Every answer cites its sources, and a
  question outside the knowledge base gets 「資料庫中找不到依據」. A rule-based
  answerability check also refuses questions about standards the notes don't contain.
  Runs fully offline: BM25 plus a local ONNX embedding model, with an LLM as an option.
* **Evaluated like an experiment, not a demo.**
  * 140 questions across a dev split and **five held-out splits**, each committed to git
    *before* the change it measures; parameters were tuned on dev only.
  * Five rounds of fixes, each with before/after numbers, an ablation of ranking methods
    and an error analysis.
  * Held-out test split: Hit@3 **0.86 → 1.00**, MRR **0.79 → 0.93**.
  * Full story: [`docs/rag-evaluation.md`](docs/rag-evaluation.md).
* **Agent-ready.** A read-only MCP server exposes the same service layer to AI agents,
  tested end to end over stdio.
* **Shippable.** One `docker compose up`, SQLite or PostgreSQL, Alembic migrations,
  structured logs and CI (ruff, mypy, tests, offline eval, Docker health check).

| Run detail: spectrum, limits, worst points, harmonic candidates | Rework verification report |
|---|---|
| ![Spectrum with limit lines and worst points](docs/img/spectrum.png) | ![Before/after compare report](docs/img/compare-report.png) |

Demo video (90 s, silent with captions): [`docs/media/demo.mp4`](docs/media/demo.mp4) ·
Q&A with citations: [`docs/img/ask.png`](docs/img/ask.png) ·
Acceptance checklist against the spec: [`docs/acceptance.md`](docs/acceptance.md)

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
| Import + analysis of a 10,009-point RE scan, full service path (parse, store in SQLite, evaluate) | **0.73 s** median of 5 on Python 3.13 (core parse 0.05 s + evaluate 0.50 s); **0.88–1.08 s** on Python 3.12 across two fresh-clone runs | `make bench` |
| Tests | **169** passed (unit, API, golden reports, MCP over stdio, eval) | `make test` |
| Coverage | **96 %** overall, **99 %** for `emc_labops/core` | `make cov` |
| RAG Hit@3 / MRR / nDCG@3, **held-out test split** (30 questions) | **1.00 / 0.93 / 0.92** hybrid · **1.00 / 0.98 / 0.93** BM25-only | `make model && make eval` / `make eval-bm25` |
| RAG citation accuracy, test split (strict · lenient) | **0.85 · 0.95** hybrid · **0.94 · 0.96** BM25-only | `make eval` / `make eval-bm25` |
| Refusal on should-refuse questions, test split | **1.00** (8/8) in both modes | `make eval` |
| False refusals, test split | **0.09** hybrid (2/22) · **0.18** BM25-only (4/22) | `make eval` / `make eval-bm25` |
| Fusion change on a fresh held-out split (test4): Hit@3 / MRR / citation accuracy | **0.90 / 0.85 / 0.84 → 1.00 / 1.00 / 0.93** (RRF → convex fusion) | `make ablation` |
| Answerability check on a fresh held-out split (test5): refusal rate | **0.88 → 1.00**, false refusals 0.00 → 0.00 | `make eval` |

Bench machines: 4-vCPU cloud VMs (Intel Xeon @ 2.30 GHz on 2026-12-04, @ 2.10 GHz for the
slower fresh-clone run on 2026-12-07);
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
  a convex combination of normalised scores (`rag_fusion`; RRF is available). The model is
  downloaded once with `make model`; without it the system runs **BM25-only** and says so in `/health` and in eval results.
* Every answer lists its citations (file § section, or case id). If no retrieved chunk passes
  the grounding threshold the answer is **「資料庫中找不到依據」**.
* Answers are extractive (quoted snippets) unless `llm_enabled: true` **and**
  `ANTHROPIC_API_KEY` is set in the environment; an LLM answer without a valid `[n]`
  citation is discarded in favour of the extractive one.

### Evaluation details

**Full write-up — iteration log, ranking ablation, graded relevance, error analysis and
threats to validity: [`docs/rag-evaluation.md`](docs/rag-evaluation.md).**

`make eval` runs the 140 questions in `eval/questions.yaml` against a fresh database seeded
with the demo data and writes `eval/results/<date>.json`; `make eval-bm25` runs them with
the embedding model disabled, and `make ablation` compares ranking methods.

The splits:
* `dev` (22 questions) is the only split used for tuning.
* Five held-out splits, each committed to git before the change it measures:
  * `test` (30): the main numbers;
  * `test2` (20): Chinese questions about English cases;
  * `test3` (24): English questions about Chinese notes;
  * `test4` (24): written before the fusion change;
  * `test5` (20): written before the answerability check.

Should-refuse questions are EMC-adjacent on purpose (ESD, surge, CISPR 25, MIL-STD-461,
FCC Part 15).

Hybrid mode, extractive answers, current configuration
([hybrid](eval/results/2026-12-07.json), [BM25-only](eval/results/2026-12-07-bm25.json)):

| Hybrid | dev | **test** | test2 | test3 | test4 | test5 |
|---|---|---|---|---|---|---|
| Hit@3 | 1.00 | **1.00** | 1.00 | 1.00 | 1.00 | 1.00 |
| MRR | 0.97 | **0.93** | 0.97 | 0.95 | 1.00 | 1.00 |
| nDCG@3 (graded) | 0.92 | **0.92** | 0.95 | 0.97 | 0.97 | 0.96 |
| Citation accuracy, strict | 0.97 | **0.85** | 0.91 | 0.92 | 0.93 | 1.00 |
| Citation accuracy, lenient | 1.00 | **0.95** | 1.00 | 0.95 | 0.98 | 1.00 |
| Refusal rate (should-refuse) | 1.00 | **1.00** | 0.75 | 1.00 | 1.00 | 1.00 |
| False refusals (answerable) | 0.00 | **0.09** | 0.00 | 0.15 | 0.00 | 0.00 |

How it got here, each round measured on a split written before it:

| Round | Change | Held-out effect (hybrid) |
|---|---|---|
| 1 | Secondary citations within 0.10 cosine of the best hit | test citation accuracy 0.71 → 0.77 |
| 2 | Chinese `summary_zh` on cases | test2 citation accuracy 0.54 → 0.67, Hit@3 0.94 → 1.00 |
| 3 | `EN:` line per note section; secondary citations need 30 % term coverage | test3 citation accuracy 0.72 → 0.85, false refusals 0.25 → 0.20 |
| 4 | Convex score fusion instead of reciprocal rank fusion | test4 MRR 0.85 → 1.00, citation accuracy 0.84 → 0.93 |
| 5 | Refuse questions about standards the cited chunks don't name | test5 refusal rate 0.88 → 1.00 |

What the ablation found:
* On this corpus the embedding model helps mostly with *grounding*, not ranking. With it,
  cross-lingual questions are answered instead of refused: test3 false refusals are 0.15
  with the model and 0.40 without it.
* BM25 ranking alone is about as good as the fused ranking.
* Plain RRF is worse than either.

**Graded relevance.** The lenient metrics also count citations of a case's *related*
notes, which come from a fixed per-case table (`eval/related_sources.yaml`). That table
was written after the error analysis, so the strict numbers remain the headline.

Remaining errors in hybrid mode, 19 of 140 (details in the write-up):
* a related or extra source cited next to the right one (12);
* paraphrased or exact-value questions refused (5);
* one EMC-adjacent question answered (c17);
* one wrong single citation (t03).

Hit@3 is 1.00 on every split, so it no longer separates variants; MRR, nDCG@3, citation
accuracy and false refusals do. The set is small and written by the author, so treat the
numbers as a regression check, not a benchmark.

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
