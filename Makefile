PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
PY := $(BIN)/python
PIP := $(BIN)/pip

.PHONY: install install-runtime run test lint check simulate icons clean

install:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install -r requirements-dev.txt

install-runtime:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install -r requirements.txt

run:
	$(PYTHON) scripts/run_local.py --host 127.0.0.1 --port 8000

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check .
	$(PY) -m compileall -q app tests scripts simulate.py
	node --check static/app.js
	node --check static/speech.js
	node --check scripts/demo-bridge.js
	@if grep -RIn "innerHTML" static scripts/demo-bridge.js; then \
		echo "innerHTML is forbidden in static/"; \
		exit 1; \
	fi

check: lint test

simulate:
	$(PY) simulate.py

icons:
	$(PY) scripts/make_icons.py

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
