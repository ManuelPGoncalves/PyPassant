PY ?= .venv/bin/python

.PHONY: install test lint bench puzzles ifs fetch-puzzles plots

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

plots:  # README charts from the swarm's history (needs .[plots])
	$(PY) bench/plot.py

ifs:
	$(PY) bench/ifcount.py

fetch-puzzles:
	$(PY) bench/puzzles/fetch.py -n 5000
