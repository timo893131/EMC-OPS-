# Deployment

Designed for on-premises / intranet deployment. No outbound network access is needed at run time.

## One command

```bash
docker compose up            # builds the image on first run
```

Open <http://localhost:8000> (pages) and <http://localhost:8000/docs> (OpenAPI).
On first start with an empty database the synthetic demo data set is generated and imported
(`EMC_LABOPS_SEED_DEMO=true`, default in compose). Set it to `false` for a clean install.

Data lives in the `labops-data` volume (`/data` in the container): the SQLite database and the
generated demo files. The image contains no data other than the demo generator.

## Configuration

All settings come from `config.yaml` and can be overridden with environment variables
(see `.env.example`): `EMC_LABOPS_DATABASE_URL`, `EMC_LABOPS_GUARD_BAND_DB`,
`EMC_LABOPS_LIMITS_DIR`, `EMC_LABOPS_MAX_UPLOAD_MB`, `EMC_LABOPS_SEED_DEMO`,
`EMC_LABOPS_LLM_ENABLED`, `EMC_LABOPS_LOG_JSON`, `EMC_LABOPS_KNOWLEDGE_DIR`,
`EMC_LABOPS_EMBEDDING_MODEL_DIR`. The clock list for harmonic hints is in
`config.yaml`; mount your own file over `/app/config.yaml` to change it.

## Knowledge base, embedding model and LLM

* Notes are copied into the image at `/app/knowledge`; mount your own directory there to
  index your Markdown / text / PDF documents.
* Hybrid retrieval needs the local embedding model. Run `make model` once on a machine with
  internet access (or set `EMC_LABOPS_MODEL_MIRROR` to an internal mirror) and copy
  `models/` next to `compose.yaml`; compose mounts it read-only at `/app/models`. Without it
  the service runs BM25-only and `/health` reports `"mode": "bm25"`.
* LLM answers are off by default. To enable them set `EMC_LABOPS_LLM_ENABLED=true` and
  `ANTHROPIC_API_KEY` in `.env` (never in `config.yaml`); this is the only feature that
  needs outbound network access.

## PostgreSQL

```bash
# .env
POSTGRES_PASSWORD=<choose one>
EMC_LABOPS_DATABASE_URL=postgresql+psycopg://labops:<same password>@postgres:5432/labops
```

```bash
docker compose --profile postgres up
```

## Image

* multi-stage build, pinned dependencies (`requirements.lock`), runs as non-root `labops` (uid 10001)
* `HEALTHCHECK` calls `/health` (database status, run count, limit tables, index status)
* logs are JSON lines on stdout (one line per request with method, path, status, ms)

### Restricted networks

If Docker Hub is rate-limited or blocked, build from a mirror:

```bash
docker build --build-arg PYTHON_IMAGE=mirror.gcr.io/library/python:3.12-slim -t emc-labops:local .
docker compose up --no-build
```

## Not included

User accounts / permissions are out of scope: put the service behind your reverse proxy or SSO.
