#!/usr/bin/env python3
"""No regressions: does this checkout still play at least as well as a base commit?

CI runs this on every push and pull request; `make regress` runs it against main.

1. Smoke: against the random mover, no illegal, crashed or late moves, and at least 90%
   of the points once the rulebook plays (the swarm judge's bar; not on the zero line).
2. Same moves: both checkouts choose a move in the same fixed positions. The engine is
   deterministic, so if every move matches, nothing else needs checking.
3. If they differ: a match between the two. It fails only when this checkout is clearly
   weaker, with its whole 95% interval below zero. With --sprt it plays the full test
   a new rule must pass instead. With --puzzles, both also solve the hidden puzzles:
   reported, and flagged if this checkout drops more than two points.

Examples:
  python bench/regress.py --base main
  python bench/regress.py --base main --expect-same   # a refactor must not change play
  python bench/regress.py --base main --sprt          # the test a new rule must pass
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from pathlib import Path

import chess
import chess.engine

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import referee  # noqa: E402

PRACTICE = HERE / "puzzles" / "practice.csv"
HIDDEN = HERE / "puzzles" / "lichess_sample.csv"
PUZZLE_DROP = 2.0  # points of accuracy before a drop is flagged
CORES = os.cpu_count() or 2


def export(ref: str, dest: Path) -> Path:
    """`ref` as a clean tree: a commit is unpacked with git archive, a folder used as is."""
    found = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    if found.returncode != 0:
        if Path(ref).is_dir():
            return Path(ref).resolve()
        raise SystemExit(f"--base {ref}: not a commit or a folder")
    dest.mkdir(parents=True)
    tar = subprocess.Popen(["tar", "-x", "-C", str(dest)], stdin=subprocess.PIPE)
    subprocess.run(["git", "archive", found.stdout.strip()], cwd=REPO, stdout=tar.stdin, check=True)
    tar.stdin.close()
    if tar.wait() != 0:
        raise SystemExit("could not unpack the base")
    return dest


def short(ref: str) -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short", ref], cwd=REPO, capture_output=True, text=True
    )
    return out.stdout.strip() or ref


def positions(playouts: int = 300, puzzles: int = 300) -> list[chess.Board]:
    """Fixed test positions: random playouts (history kept) and practice puzzles."""
    rng = random.Random(2026)
    boards: list[chess.Board] = []
    while len(boards) < playouts:
        board = chess.Board()
        for _ in range(rng.randint(0, 120)):
            moves = list(board.legal_moves)
            if not moves:
                break
            board.push(rng.choice(moves))
        if not board.is_game_over():
            boards.append(board)
    with open(PRACTICE, newline="") as f:
        for row in islice(csv.DictReader(f), puzzles):
            board = chess.Board(row["FEN"])
            board.push_uci(row["Moves"].split()[0])
            boards.append(board)
    return boards


def moves_of(spec: str, boards: list[chess.Board]) -> list[str]:
    """The engine's move in each position, asked over UCI like the referee does."""
    cmd, env = referee.engine_command(spec)
    with chess.engine.SimpleEngine.popen_uci(cmd, env=env) as engine:
        return [engine.play(b, chess.engine.Limit(time=0.1)).move.uci() for b in boards]


def puzzle_accuracy(tree: Path, out: Path) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": str(tree / "src")}
    cmd = [sys.executable, str(HERE / "puzzles" / "run_puzzles.py")]
    cmd += ["--file", str(HIDDEN), "--json", str(out)]
    return subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL)


def elo_text(s: dict) -> str:
    if s["elo"] is None:
        return "100%" if s["score"] == 1 else "0%"
    lo, hi = s["elo_95"]
    lo_text = "-inf" if lo is None else f"{lo:+.0f}"
    hi_text = "+inf" if hi is None else f"{hi:+.0f}"
    return f"{s['elo']:+.1f} Elo [{lo_text}, {hi_text}]"


class Report:
    def __init__(self, title: str) -> None:
        self.title = title
        self.rows: list[str] = []
        self.notes: list[str] = []
        self.failed = False

    def add(self, check: str, result: str, verdict: str) -> None:
        self.failed |= verdict == "fail"
        self.rows.append(f"| {check} | {result} | {verdict} |")
        print(f"{verdict.upper():>7}  {check}: {result}", flush=True)

    def note(self, text: str) -> None:
        self.notes.append(text)
        print(text, flush=True)

    def text(self) -> str:
        table = ["| Check | Result | |", "|---|---|---|", *self.rows]
        return "\n\n".join([f"## {self.title}", "\n".join(table), *self.notes]) + "\n"


def smoke(report: Report, pairs: int) -> None:
    r = referee.main(["pypassant", "random", "--pairs", str(pairs), "--seed", "11", "--quiet"])
    zero = (REPO / ".zero-line").exists()
    score = r["stats"]["score"] or 0.0
    wdl = r["wdl"]
    result = f"{wdl.get('W', 0)}-{wdl.get('D', 0)}-{wdl.get('L', 0)} (W-D-L), {score:.0%}"
    if r["forfeits"]:
        report.add("Smoke vs random", f"{result}, forfeits {r['forfeits']}", "fail")
    elif not zero and score < 0.9:
        report.add("Smoke vs random", f"{result}: under 90%", "fail")
    else:
        report.add("Smoke vs random", result + (" (zero line: legality only)" * zero), "pass")


def same_moves(report: Report, base: Path, expect_same: bool) -> bool:
    boards = positions()
    specs = ["pypassant", f"pypassant@{base}"]
    with ThreadPoolExecutor(2) as pool:
        mine, theirs = pool.map(lambda spec: moves_of(spec, boards), specs)
    differ = [i for i, (a, b) in enumerate(zip(mine, theirs, strict=True)) if a != b]
    if not differ:
        report.add("Same moves as the base", f"all {len(boards)} positions", "pass")
        return True
    verdict = "fail" if expect_same else "changed"
    report.add("Same moves as the base", f"{len(differ)} of {len(boards)} differ", verdict)
    examples = [f"`{boards[i].fen()}`: {mine[i]} (base {theirs[i]})" for i in differ[:3]]
    report.note("Differences, for example:\n\n" + "\n".join(f"- {e}" for e in examples))
    if expect_same:
        report.note(
            "This change was expected to leave play alone (`--expect-same`; CI asks that "
            "of a pull request that doesn't touch the rulebook). If changing play is the "
            "point, a maintainer adds the `changes-play` label, and a match against the "
            "base decides instead."
        )
    return False


def match(report: Report, base: Path, args: argparse.Namespace) -> None:
    argv = ["pypassant", f"pypassant@{base}", "--seed", "7", "--concurrency", str(CORES)]
    if args.sprt:
        argv += ["--sprt", "--pairs", str(args.sprt_pairs), "--min-pairs", "50"]
        argv += ["--elo0", str(args.elo0), "--elo1", str(args.elo1)]
    else:
        argv += ["--pairs", str(args.pairs)]
    r = referee.main(argv)
    s = r["stats"]
    mine = r["forfeits"].get("pypassant", 0)
    games = f"{s['games']} games"
    if mine:
        report.add("Match vs the base", f"{mine} forfeits by this checkout", "fail")
    elif args.sprt:
        ok = s["sprt"].startswith("H1")
        result = f"{elo_text(s)}, {games}: SPRT [{args.elo0:g}, {args.elo1:g}] {s['sprt']}"
        report.add("SPRT vs the base", result, "pass" if ok else "fail")
    else:
        hi = s["elo_95"][1] if s["elo_95"] else None
        worse = s["score"] == 0 or (hi is not None and hi < 0)
        report.add(
            "Match vs the base",
            f"{elo_text(s)}, {games}" + (": clearly weaker" if worse else ""),
            "fail" if worse else "pass",
        )


def puzzles(report: Report, base: Path, tmp: Path) -> None:
    runs = {
        "mine": puzzle_accuracy(REPO, tmp / "mine.json"),
        "base": puzzle_accuracy(base, tmp / "base.json"),
    }
    if any([p.wait() != 0 for p in runs.values()]):  # a list: wait for both
        report.add("Hidden puzzles", "the puzzle run crashed", "fail")
        return
    acc = {k: json.loads((tmp / f"{k}.json").read_text())["accuracy"] for k in runs}
    delta = acc["mine"] - acc["base"]
    verdict = "warning" if delta < -PUZZLE_DROP else "pass"
    report.add("Hidden puzzles", f"{acc['mine']}% (base {acc['base']}%, {delta:+.1f})", verdict)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--base", help="a commit or a folder to compare with (none: smoke only)")
    p.add_argument("--expect-same", action="store_true", help="fail if play changed at all")
    p.add_argument("--pairs", type=int, default=400, help="match length (default 400 pairs)")
    p.add_argument("--sprt", action="store_true", help="play the full SPRT instead")
    p.add_argument("--sprt-pairs", type=int, default=3000)
    p.add_argument("--elo0", type=float, default=0.0)
    p.add_argument("--elo1", type=float, default=10.0)
    p.add_argument("--puzzles", action="store_true", help="also compare the hidden puzzles")
    p.add_argument("--smoke-pairs", type=int, default=20)
    p.add_argument("--summary", help="append the Markdown report here (CI's step summary)")
    args = p.parse_args(argv)

    title = "No regressions" + (f": this checkout vs {short(args.base)}" if args.base else "")
    report = Report(title)
    smoke(report, args.smoke_pairs)
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        if args.base:
            base = export(args.base, tmp / "base")
            if not same_moves(report, base, args.expect_same) and not args.expect_same:
                if args.puzzles:
                    puzzles(report, base, tmp)
                match(report, base, args)
        else:
            report.note("No base to compare with, so only the smoke test ran.")
    if args.summary:
        with open(args.summary, "a") as f:
            f.write(report.text())
    print("FAILED" if report.failed else "OK")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
