#!/usr/bin/env python3
"""The benchmark: matches against the anchors, puzzle accuracy, if count.

Writes bench/results/<timestamp>.json and appends one row to
bench/results/history.csv (the data behind the README's Elo-vs-ifs chart).

Note: Elo here is *relative to each anchor*, not an absolute rating. Absolute
numbers need calibrated anchors (e.g. Stockfish at fixed levels), coming later.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "puzzles"))

import ifcount  # noqa: E402
import referee  # noqa: E402
import run_puzzles  # noqa: E402

RESULTS = HERE / "results"


def public(text: str) -> str:
    """Results get published: paths relative to the repo, and never the home folder."""
    return text.replace(str(HERE.parent) + "/", "").replace(str(Path.home()), "~")


HISTORY = RESULTS / "history.csv"
COLUMNS = [
    "date",
    "commit",
    "ifs",
    "lines",
    "rule_modules",
    "vs_random_score",
    "vs_greedy_score",
    "vs_greedy_elo",
    "puzzle_accuracy",
    "mate_in_2",
    "forks",
    "forfeits",
]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pairs", type=int, default=100, help="game pairs per anchor")
    p.add_argument("--puzzles", type=int, help="limit the number of puzzles")
    p.add_argument("--concurrency", type=int)
    args = p.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    RESULTS.mkdir(exist_ok=True)
    report: dict = {"date": time.strftime("%Y-%m-%d %H:%M"), "commit": referee.git_commit(HERE)}

    report["rulebook"] = ifcount.count()
    print(f"rulebook: {report['rulebook']['ifs']} if statements")

    report["matches"] = {}
    for anchor in ("random", "greedy"):
        argv = [
            "pypassant",
            anchor,
            "--pairs",
            str(args.pairs),
            "--quiet",
            "--pgn",
            str(RESULTS / "games" / f"{stamp}-{anchor}.pgn"),
        ]
        if args.concurrency:
            argv += ["--concurrency", str(args.concurrency)]
        match = referee.main(argv)
        report["matches"][anchor] = match
        s = match["stats"]
        print(
            f"vs {anchor}: {match['wdl']}  elo {referee.format_elo(s)}  "
            f"forfeits {match['forfeits'] or 0}"
        )

    report["puzzles"] = run_puzzles.run(HERE / "puzzles" / "lichess_sample.csv", args.puzzles)
    print(f"puzzles: {report['puzzles']['accuracy']}% of {report['puzzles']['puzzles']}")

    (RESULTS / f"{stamp}.json").write_text(public(json.dumps(report, indent=2)) + "\n")

    themes = report["puzzles"]["by_theme"]
    forfeits = sum(sum(m["forfeits"].values()) for m in report["matches"].values())
    row = {
        "date": report["date"],
        "commit": report["commit"],
        "ifs": report["rulebook"]["ifs"],
        "lines": report["rulebook"]["lines"],
        "rule_modules": report["rulebook"]["rule_modules"],
        "vs_random_score": report["matches"]["random"]["stats"]["score"],
        "vs_greedy_score": report["matches"]["greedy"]["stats"]["score"],
        "vs_greedy_elo": report["matches"]["greedy"]["stats"]["elo"],
        "puzzle_accuracy": report["puzzles"]["accuracy"],
        "mate_in_2": themes.get("mateIn2", {}).get("accuracy"),
        "forks": themes.get("fork", {}).get("accuracy"),
        "forfeits": forfeits,
    }
    new = not HISTORY.exists()
    with open(HISTORY, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if new:
            writer.writeheader()
        writer.writerow(row)
    print(f"wrote {RESULTS / (stamp + '.json')} and appended {HISTORY.name}")


if __name__ == "__main__":
    main()
