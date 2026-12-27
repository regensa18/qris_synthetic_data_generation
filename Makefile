VENV ?= .venv
PYTHON ?= python3
PORT ?= 8001
BIN := $(VENV)/bin

.PHONY: install api test generate notebooks

install: ## create the venv and install dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN)/pip install -r requirements-dev.txt

api: ## run the HTTP API with auto-reload (http://localhost:$(PORT)/docs)
	$(BIN)/uvicorn api.app:app --reload --reload-exclude $(abspath $(VENV)) --port $(PORT)

test: ## run the test suite
	$(BIN)/python -m pytest tests

generate: ## write the default merchants to synthetic_merchants*/
	$(BIN)/python generator.py

notebooks: ## install the notebook extras
	$(BIN)/pip install -r requirements-notebooks.txt
