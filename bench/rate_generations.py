#!/usr/bin/env python3
"""Rate every generation of the swarm's rulebook on one scale: the README's top chart.

    python bench/rate_generations.py                    # every generation, 250 pairs each
    python bench/rate_generations.py --gens 0,13 --pairs 20

A generation is one merged change, and the swarm's history lists its commit. Each
one is exported with `git archive` and played by calibrate.py against Maia 1100 and
Maia 1300, from the same openings every time, so the ratings are comparable. The
result goes to bench/results/ratings.json; `make plots` draws it.

Needs the engines in bench/engines/ (see bench/engines/README.md). About a minute per
generation at 250 pairs on 8 cores.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RESULTS = HERE / "results"
LIVE_HISTORY = REPO.parent / "pypassant-swarm" / "state" / "history.csv"
ANCHORS = ("maia-1100", "maia-1300")
SCALE = "Lichess (human)"


def export(commit: str, dest: Path) -> None:
    """The rulebook as it was at `commit`, as plain files (no checkout, no worktree)."""
    dest.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "archive", commit], cwd=REPO, check=True, capture_output=True
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)


def rate(checkout: Path, pairs: int, out: Path) -> dict:
    subprocess.run(
        [
            sys.executable,
            str(HERE / "calibrate.py"),
            f"pypassant@{checkout}",
            "--only",
            ",".join(ANCHORS),
            "--pairs",
            str(pairs),
            "--out",
            str(out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return json.loads(out.read_text())


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default = LIVE_HISTORY if LIVE_HISTORY.exists() else RESULTS / "swarm" / "history.csv"
    p.add_argument("--history", type=Path, default=default, help="the swarm's history.csv")
    p.add_argument("--pairs", type=int, default=250, help="game pairs per anchor")
    p.add_argument("--gens", help="comma-separated generations (default: all)")
    p.add_argument("--out", type=Path, default=RESULTS / "ratings.json")
    args = p.parse_args(argv)

    with open(args.history) as f:
        history = list(csv.DictReader(f))
    if args.gens:
        wanted = {int(g) for g in args.gens.split(",")}
        history = [row for row in history if int(row["gen"]) in wanted]

    generations = []
    with tempfile.TemporaryDirectory() as tmp:
        for row in history:
            gen = int(row["gen"])
            checkout = Path(tmp) / f"gen{gen}"
            export(row["commit"], checkout)
            result = rate(checkout, args.pairs, Path(tmp) / f"gen{gen}.json")
            estimate = result["estimates"][SCALE]
            generations.append(
                {
                    "gen": gen,
                    "commit": row["commit"],
                    "lane": row["lane"],
                    "summary": row["summary"],
                    "ifs": int(row["ifs"]),
                    "rating": estimate["rating"],
                    "plus_minus_95": estimate["plus_minus_95"],
                    "scores": {m["anchor"]: m["stats"]["score"] for m in result["matches"]},
                }
            )
            print(f"gen {gen}: about {estimate['rating']} (±{estimate['plus_minus_95']})")

    args.out.write_text(
        json.dumps(
            {
                "scale": SCALE,
                "anchors": list(ANCHORS),
                "games_per_anchor": 2 * args.pairs,
                "generations": generations,
            },
            indent=1,
        )
        + "\n"
    )
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
