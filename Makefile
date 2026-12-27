.PHONY: install run serve test lint

PYTHON ?= python3
DATA_DIR ?= ./data
OUTPUT_DIR ?= ./var

install:
	$(PYTHON) -m pip install -e ".[dev]"

run:
	$(PYTHON) -m cohortguard run --data-dir "$(DATA_DIR)" --output-dir "$(OUTPUT_DIR)"

serve:
	$(PYTHON) -m cohortguard serve --store "$(OUTPUT_DIR)/curated.duckdb" --host 127.0.0.1 --port 8000

test:
	$(PYTHON) -m pytest -v

lint:
	$(PYTHON) -m ruff check cohortguard tests
