PY ?= python
DEMO_DIR ?= data/demo

.PHONY: help install model eval eval-bm25 ablation mcp demo-data validate-limits test cov lint format typecheck check bench serve seed-demo docker-build up lock

help:
	@grep -E '^[a-z-]+:' Makefile | cut -d: -f1

install:
	$(PY) -m pip install -e ".[dev,vectors,llm]"

# Download the local embedding model (~230 MB, once). Without it RAG runs BM25-only.
model:
	$(PY) scripts/download_model.py

# RAG evaluation: Hit@3, citation accuracy, refusal rate -> eval/results/<date>.json
eval:
	$(PY) eval/run_eval.py

# Same evaluation with the embedding model disabled (BM25-only), for comparison
eval-bm25:
	EMC_LABOPS_EMBEDDING_MODEL_DIR=none $(PY) eval/run_eval.py --suffix=-bm25

# Ranking/fusion ablation on all eval splits (needs `make model`) -> eval/results/ablation-<date>.json
ablation:
	$(PY) eval/ablation.py

# Read-only MCP server on stdio (for Claude Desktop or any MCP client)
mcp:
	$(PY) -m emc_labops.cli mcp

demo-data:
	$(PY) scripts/generate_demo_data.py --out $(DEMO_DIR)

validate-limits:
	$(PY) -m emc_labops.cli validate-limits limits

test:
	$(PY) -m pytest

cov:
	$(PY) -m pytest --cov=emc_labops --cov-report=term-missing

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .
	ruff check --fix .

typecheck:
	mypy

check: lint typecheck test

bench:
	$(PY) scripts/bench.py

serve:
	EMC_LABOPS_SEED_DEMO=true $(PY) -m emc_labops.cli serve

seed-demo:
	$(PY) -m emc_labops.cli seed-demo

docker-build:
	docker build -t emc-labops:local .

up:
	docker compose up

lock:
	uv pip compile pyproject.toml --extra postgres --extra vectors --extra llm --python-version 3.12 -o requirements.lock
