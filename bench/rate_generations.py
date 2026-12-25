#!/usr/bin/env python3
"""Play generations of a swarm line against fixed opponents: the README's top chart.

    python bench/rate_generations.py                    # the zero line, every generation
    python bench/rate_generations.py --gens 0,17,29 --pairs 100
    python bench/rate_generations.py --line head-start  # the line grown from the seed
    python bench/rate_generations.py --anchors maia-1100,maia-1300
    python bench/rate_generations.py --gens 30 --pairs 150 --seed 2027  # other openings

A generation is one merged change, and the swarm's history lists its commit. Each
one is exported with `git archive` and played by calibrate.py against the same
opponents, from the same openings every time, so the results are comparable:

* zero (the default): a random mover, Maia 1100 and Stockfish 1320, the climb chart's
  three opponents. A generation too weak for a rated opponent still gets its scores.
  Writes bench/results/ratings-zero.json.
* head-start: Maia 1100 and Maia 1300. Writes bench/results/ratings.json.

`--anchors` takes calibrate.py's names; `head-start-gen0` and `head-start-gen13` add the
head-start line's generations as rated opponents. `make plots` draws the results. Needs
the engines in bench/engines/ (see bench/engines/README.md). Games against Stockfish are
the slow ones: about 4 minutes per generation at 100 pairs on 8 cores.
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
SCALE = "Lichess (human)"
LINES = {
    "head-start": {
        "home": REPO.parent / "pypassant-swarm",
        "snapshot": RESULTS / "swarm" / "history.csv",
        "anchors": ("maia-1100", "maia-1300"),
        "out": RESULTS / "ratings.json",
    },
    "zero": {
        "home": REPO.parent / "pypassant-swarm-zero",
        "snapshot": RESULTS / "swarm-zero" / "history.csv",
        "anchors": ("random", "maia-1100", "stockfish-1320"),
        "out": RESULTS / "ratings-zero.json",
    },
}


def export(commit: str, dest: Path) -> None:
    """The rulebook as it was at `commit`, as plain files (no checkout, no worktree)."""
    dest.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "archive", commit], cwd=REPO, check=True, capture_output=True
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)


def head_start_rungs(tmp: Path) -> list[str]:
    """The head-start line's generation 0 (the hand-written seed) and generation 13, as
    rated anchors: --extra-anchor arguments for calibrate.py."""
    rated = json.loads((RESULTS / "ratings.json").read_text())["generations"]
    by_gen = {g["gen"]: g for g in rated}
    args = []
    for gen in (0, 13):
        g = by_gen[gen]
        checkout = tmp / f"head-start-gen{gen}"
        export(g["commit"], checkout)
        spec = f"pypassant@{checkout}@{g['rating']}+-{g['plus_minus_95']}"
        args += ["--extra-anchor", f"head-start-gen{gen}={spec}"]
    return args


def rate(
    checkout: Path, anchors: tuple, extra: list[str], pairs: int, seed: int, out: Path
) -> dict:
    subprocess.run(
        [
            sys.executable,
            str(HERE / "calibrate.py"),
            f"pypassant@{checkout}",
            "--only",
            ",".join(anchors),
            "--pairs",
            str(pairs),
            "--seed",
            str(seed),
            "--out",
            str(out),
            *extra,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return json.loads(out.read_text())


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--line", choices=sorted(LINES), default="zero")
    p.add_argument("--history", type=Path, help="the swarm's history.csv (default: the line's)")
    p.add_argument("--pairs", type=int, default=250, help="game pairs per anchor")
    p.add_argument("--gens", help="comma-separated generations (default: all)")
    p.add_argument(
        "--seed", type=int, default=2026, help="which openings: another seed, other games"
    )
    p.add_argument("--out", type=Path, help="default: the line's ratings file")
    p.add_argument(
        "--anchors", help="comma-separated opponents, in place of the line's (calibrate.py's names)"
    )
    args = p.parse_args(argv)
    line = LINES[args.line]
    anchors = tuple(args.anchors.split(",")) if args.anchors else line["anchors"]
    if args.history is None:
        live = line["home"] / "state" / "history.csv"
        args.history = live if live.exists() else line["snapshot"]
    args.out = args.out or line["out"]

    with open(args.history) as f:
        history = list(csv.DictReader(f))
    if args.gens:
        wanted = {int(g) for g in args.gens.split(",")}
        history = [row for row in history if int(row["gen"]) in wanted]

    generations = []
    with tempfile.TemporaryDirectory() as tmp:
        wants_rungs = any(a.startswith("head-start-gen") for a in anchors)
        extra = head_start_rungs(Path(tmp)) if wants_rungs else []
        for row in history:
            gen = int(row["gen"])
            checkout = Path(tmp) / f"gen{gen}"
            export(row["commit"], checkout)
            out = Path(tmp) / f"gen{gen}.json"
            result = rate(checkout, anchors, extra, args.pairs, args.seed, out)
            estimate = result["estimates"].get(SCALE, {})
            scores = {m["anchor"]: m["stats"]["score"] for m in result["matches"]}
            generations.append(
                {
                    "gen": gen,
                    "commit": row["commit"],
                    "lane": row["lane"],
                    "summary": row["summary"],
                    "ifs": int(row["ifs"]),
                    "rating": estimate.get("rating"),
                    "plus_minus_95": estimate.get("plus_minus_95"),
                    "scores": scores,
                    "estimates": result["estimates"],
                }
            )
            if estimate:
                print(f"gen {gen}: about {estimate['rating']} (±{estimate['plus_minus_95']})")
            else:
                played = ", ".join(f"{s:.0%} vs {a}" for a, s in scores.items() if s is not None)
                print(f"gen {gen}: too weak to rate yet ({played})")

    args.out.write_text(
        json.dumps(
            {
                "scale": SCALE,
                "line": args.line,
                "anchors": list(anchors),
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
