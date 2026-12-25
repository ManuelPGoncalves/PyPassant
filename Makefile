PY ?= .venv/bin/python

.PHONY: install test lint bench puzzles ifs fetch-puzzles plots sprt regress ratings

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

# Does your working tree beat $(BASE)? Game pairs until the SPRT decides (H0: +0, H1: +10 Elo).
# A simplification (same strength, less code) uses ELO0=-6 ELO1=2, as the swarm's steward does.
# SEED picks the openings: a second run with another seed is a second, independent test.
BASE ?= main
ELO0 ?= 0
ELO1 ?= 10
SEED ?= 0
sprt:
	rm -rf .sprt-base && mkdir .sprt-base && git archive $(BASE) | tar -x -C .sprt-base
	$(PY) bench/referee.py pypassant pypassant@.sprt-base --sprt --pairs 3000 \
		--elo0 $(ELO0) --elo1 $(ELO1) --seed $(SEED)

regress:  # what CI checks against $(BASE): smoke test, same moves, then a match and the puzzles
	$(PY) bench/regress.py --base $(BASE) --puzzles

ratings:  # play zero-line generations against the climb's opponents (needs bench/engines/), for `make plots`
	$(PY) bench/rate_generations.py --line zero --gens 0,1,3,6,8,9,12,14,17,19,20,23,25,29 --pairs 100

fetch-puzzles:
	$(PY) bench/puzzles/fetch.py -n 5000
