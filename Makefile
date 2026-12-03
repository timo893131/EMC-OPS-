PY ?= python
DEMO_DIR ?= data/demo

.PHONY: help install demo-data validate-limits test cov lint format typecheck check bench

help:
	@grep -E '^[a-z-]+:' Makefile | cut -d: -f1

install:
	$(PY) -m pip install -e ".[dev]"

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
