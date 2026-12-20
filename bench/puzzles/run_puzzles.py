#!/usr/bin/env python3
"""Puzzle accuracy: does the engine find the first move of each Lichess puzzle?

A puzzle's FEN is the position *before* the opponent's move; the first UCI move
is the opponent's, the second is the answer. For mate-in-one puzzles any
checkmating move counts.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import chess

from pypassant.runtime.engine import Engine

HERE = Path(__file__).resolve().parent
THEMES = [
    "mateIn1",
    "mateIn2",
    "hangingPiece",
    "fork",
    "pin",
    "skewer",
    "discoveredAttack",
    "backRankMate",
    "endgame",
    "middlegame",
    "opening",
    "advantage",
    "crushing",
    "defensiveMove",
    "promotion",
]
BANDS = [(0, 1000), (1000, 1400), (1400, 1800), (1800, 2200), (2200, 4000)]


def run(path: Path, limit: int | None = None) -> dict:
    engine = Engine()
    total = solved = 0
    by_band: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    by_theme: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    solved_by = Counter()
    with open(path, newline="") as f:
        for i, row in enumerate(csv.DictReader(f)):
            if limit is not None and i >= limit:
                break
            board = chess.Board(row["FEN"])
            moves = row["Moves"].split()
            board.push_uci(moves[0])
            answer = chess.Move.from_uci(moves[1])
            themes = set(row["Themes"].split())
            decision = engine.choose(board)
            ok = decision.move == answer
            if not ok and "mateIn1" in themes:
                board.push(decision.move)
                ok = board.is_checkmate()
            total += 1
            solved += ok
            if ok:
                solved_by[decision.module] += 1
            rating = int(row["Rating"])
            for lo, hi in BANDS:
                if lo <= rating < hi:
                    band = by_band[f"{lo}-{hi}"]
                    band[0] += ok
                    band[1] += 1
            for theme in THEMES:
                if theme in themes:
                    by_theme[theme][0] += ok
                    by_theme[theme][1] += 1

    def pct(pair):
        return round(100 * pair[0] / pair[1], 1) if pair[1] else None

    return {
        "puzzles": total,
        "solved": solved,
        "accuracy": round(100 * solved / total, 1) if total else None,
        "by_rating": {
            name: {"accuracy": pct(by_band[name]), "n": by_band[name][1]}
            for name in (f"{lo}-{hi}" for lo, hi in BANDS)
            if by_band[name][1]
        },
        "by_theme": {k: {"accuracy": pct(v), "n": v[1]} for k, v in sorted(by_theme.items())},
        "solved_by_module": dict(solved_by.most_common()),
    }


def main() -> dict:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--file", default=str(HERE / "lichess_sample.csv"))
    p.add_argument("--limit", type=int)
    p.add_argument("--json")
    args = p.parse_args()
    result = run(Path(args.file), args.limit)
    print(f"solved {result['solved']}/{result['puzzles']} ({result['accuracy']}%)")
    for band, r in result["by_rating"].items():
        print(f"  rating {band:<10} {r['accuracy']:>5}%  (n={r['n']})")
    for theme, r in result["by_theme"].items():
        print(f"  {theme:<18} {r['accuracy']:>5}%  (n={r['n']})")
    print(f"  solved by: {result['solved_by_module']}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    main()
