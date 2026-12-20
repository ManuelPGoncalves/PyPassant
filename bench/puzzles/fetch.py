#!/usr/bin/env python3
"""Fetch a sample of the Lichess puzzle database (CC0, database.lichess.org).

Streams the compressed CSV and keeps the first N puzzles (ids are random, so
this is an unbiased sample) with only the columns the benchmark needs.
Requires `curl` and `zstd` on PATH.
"""

import argparse
import csv
import subprocess
from pathlib import Path

URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
KEEP = ["PuzzleId", "FEN", "Moves", "Rating", "Themes"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-n", type=int, default=5000)
    p.add_argument("--skip", type=int, default=0, help="skip this many puzzles first")
    p.add_argument("--out", default=str(Path(__file__).with_name("lichess_sample.csv")))
    args = p.parse_args()
    proc = subprocess.Popen(
        f"curl -sSL {URL} 2>/dev/null | zstd -dc 2>/dev/null",
        shell=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    reader = csv.DictReader(proc.stdout)
    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=KEEP)
        writer.writeheader()
        written = 0
        for i, row in enumerate(reader):
            if i < args.skip:
                continue
            if written >= args.n:
                break
            writer.writerow({k: row[k] for k in KEEP})
            written += 1
    proc.kill()
    print(f"wrote {written} puzzles to {args.out}")


if __name__ == "__main__":
    main()
