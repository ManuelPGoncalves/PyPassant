PY ?= .venv/bin/python

.PHONY: install test lint bench puzzles ifs fetch-puzzles

install:
	python3 -m venv .venv
	$(PY) -m pip install -e '.[dev]'

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src tests bench
	$(PY) -m ruff format --check src tests bench

# Full benchmark: 100 pairs vs each anchor, 5,000 puzzles, if count.
bench:
	$(PY) bench/run_bench.py

puzzles:
	$(PY) bench/puzzles/run_puzzles.py

ifs:
	$(PY) bench/ifcount.py

fetch-puzzles:
	$(PY) bench/puzzles/fetch.py -n 5000
