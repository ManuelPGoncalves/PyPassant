# Results

The data behind the README's charts and numbers. The scripts that made each file are in
`bench/`.

**The zero line** (the rulebook the swarm grew from nothing, which `main` ships):

| File | What it is | Made by |
| --- | --- | --- |
| `ratings-zero.json` | generations against a random mover, Maia 1100 and Stockfish 1320 | `rate_generations.py` |
| `calibration-zero-gen29.json` | generation 29 against the whole Maia and Stockfish ladder | `calibrate.py` |
| `swarm-zero/history.csv` | every merged change: when, by which agent, the rulebook's size, its puzzle scores | the swarm |
| `swarm-zero/ledger.jsonl` | every judged submission, merged or not, with the judge's games and verdict | the swarm |
| `swarm-zero/runs.csv` | when each swarm run started and stopped, with how many agents of which model | `plot.py`, from the run log |

**The head-start line** (the control: the swarm grew a rulebook Claude wrote in one go):

| File | What it is |
| --- | --- |
| `ratings.json` | its 14 generations against Maia 1100 and 1300 |
| `calibration-seed.json`, `calibration-gen13.json` | its first and last generation against the whole ladder |
| `swarm/history.csv`, `swarm/ledger.jsonl` | its merges and judged submissions |
| `history.csv`, `20261220-151443.json` | `run_bench.py` on its starting rulebook |
