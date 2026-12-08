# Architecture

```mermaid
flowchart LR
    subgraph In["Input"]
        F["Scan files<br/>CSV · SIM-EMI export<br/>+ metadata YAML"]
        L["limits/*.yaml<br/>(source + 需以正式標準核對)"]
        K["knowledge/<br/>notes · PDF"]
    end

    F --> IMP["importers<br/>detect · validate · SHA-256"]
    IMP --> CORE
    L --> CORE

    subgraph CORE["core (pure functions, Decimal)"]
        direction TB
        C1["limits: segment lookup, log interp"]
        C2["margin: PK screen / QP·AV finals → verdict"]
        C3["peaks · compare · harmonics · trend"]
    end

    CORE --> SVC["services.LabOps<br/>(one service layer)"]
    SVC <--> DB[("SQLAlchemy DB<br/>SQLite / PostgreSQL<br/>runs · points · cases")]

    subgraph RAG["rag"]
        direction TB
        R1["index: chunk notes + cases"]
        R2["BM25 (CJK bigrams) ⊕ Qdrant vectors<br/>local ONNX embedder → convex score fusion"]
        R3["answer: grounding + citation filters + answerability<br/>citations or 「資料庫中找不到依據」<br/>extractive · optional Claude"]
    end
    K --> R1
    DB --> R1
    SVC <--> RAG

    SVC --> API["REST API<br/>FastAPI · /runs /compare /cases /ask /health"]
    SVC --> WEB["Web pages<br/>Jinja2 + Plotly (offline)"]
    SVC --> REP["Reports<br/>HTML · PDF (WeasyPrint) · Excel"]
    SVC --> MCP["MCP server (stdio)<br/>5 read-only tools"]
    SVC --> CLI["CLI<br/>analyze · compare · harmonics · ask"]
    SVC --> EV["eval/run_eval.py · ablation.py<br/>Hit@3 · MRR · nDCG · citation acc. · refusal"]

    MCP --> AG["AI agent / MCP client"]
```

## Layers

| Layer | Package | Rule |
|---|---|---|
| Import | `emc_labops/importers` | Detects the format, validates every row (errors carry the line number), hashes the file. Nothing is written to disk. |
| Core | `emc_labops/core` | Pure functions on `Decimal`; no I/O, no DB. All EMC rules live here (margin, verdict, peak selection, compare alignment, harmonic candidates). Type-checked with `mypy --strict`. |
| Persistence | `emc_labops/db` | SQLAlchemy 2 models, Alembic migrations applied at start. A verdict summary is cached on each run. |
| Service | `emc_labops/services.py` | The only entry point for API, pages, reports, CLI, MCP and eval, so they cannot disagree. |
| RAG | `emc_labops/rag` | Index built in memory on first query and after a case is added. Works BM25-only when the embedding model is absent; the LLM is optional and its answer must cite. How it was evaluated and tuned: [`rag-evaluation.md`](rag-evaluation.md). |
| Interfaces | `api/`, `web/`, `reports/`, `mcp_server.py`, `cli.py` | Thin adapters. MCP tools reuse the REST response schemas and are read-only. |

## Request flow: upload → verdict

1. `POST /runs` (or the upload page) receives the scan and its metadata.
2. The upload guard checks size, extension and file name; the importer parses in memory.
3. `LabOps.import_run` picks the limit table from the metadata, stores the points, and runs
   `core.margin.evaluate` (PK local maxima screened against QP/AV limits, final readings
   against their own limits, guard band → `FAIL > NEEDS_QP > MARGINAL > PASS`).
4. The summary is stored on the run; pages, reports and MCP read it from there.

Design decisions and their reasons: [`decisions.md`](decisions.md). Deployment:
[`deploy.md`](deploy.md).
