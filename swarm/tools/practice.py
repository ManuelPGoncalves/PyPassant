#!/usr/bin/env python3
"""Practice puzzles for swarm agents: how does the rulebook in this working tree
do on puzzles of given themes, and where exactly does it go wrong?

  .venv/bin/python swarm/tools/practice.py --themes fork,pin --show 5
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import chess

from pypassant.runtime.engine import Engine

PRACTICE = Path(__file__).resolve().parents[2] / "bench" / "puzzles" / "practice.csv"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--themes", default="", help="comma-separated, e.g. fork,mateIn2")
    p.add_argument("--limit", type=int, default=600, help="max puzzles to try")
    p.add_argument("--show", type=int, default=5, help="failures to print in detail")
    p.add_argument("--max-rating", type=int, default=4000)
    args = p.parse_args()
    wanted = {t for t in args.themes.split(",") if t}
    engine = Engine()
    tried = solved = shown = 0
    for row in csv.DictReader(PRACTICE.open()):
        themes = set(row["Themes"].split())
        if wanted and not (wanted & themes):
            continue
        if int(row["Rating"]) > args.max_rating:
            continue
        if tried >= args.limit:
            break
        board = chess.Board(row["FEN"])
        moves = row["Moves"].split()
        board.push_uci(moves[0])
        answer = chess.Move.from_uci(moves[1])
        decision = engine.choose(board)
        ok = decision.move == answer
        if not ok and "mateIn1" in themes:
            after = board.copy()
            after.push(decision.move)
            ok = after.is_checkmate()
        tried += 1
        solved += ok
        if not ok and shown < args.show:
            shown += 1
            print(f"--- puzzle {row['PuzzleId']} (rating {row['Rating']}; {row['Themes']})")
            print(f"FEN: {board.fen()}")
            print(
                f"answer: {board.san(answer)}   played: {board.san(decision.move)} "
                f"({decision.module}: {decision.reason})"
            )
            for line in engine.rank(board)[:3]:
                print(
                    f"   {line.score:>7.0f} {board.san(line.proposal.move):<7} "
                    f"{line.proposal.module}: {line.proposal.reason}"
                )
    label = ",".join(sorted(wanted)) or "all themes"
    pct = 100 * solved / tried if tried else 0
    print(f"\n{label}: solved {solved}/{tried} ({pct:.1f}%)")


if __name__ == "__main__":
    main()
