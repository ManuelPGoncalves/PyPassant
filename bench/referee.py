#!/usr/bin/env python3
"""The trusted referee: plays game pairs between two UCI engines and keeps score.

The referee owns the board. Every move an engine sends is checked here;
an illegal move, a crash, or a move slower than --max-move-time loses the game.
Draws (threefold, 50-move, insufficient material, stalemate) are claimed
automatically; games longer than --max-plies are adjudicated as draws.

Engine specs:
  pypassant            the checkout this script lives in
  pypassant@PATH       another checkout (e.g. a git worktree), for new-vs-old tests
  random | greedy      the built-in anchors in bench/anchors
  uci:COMMAND          any UCI engine, e.g. "uci:stockfish"
  "uci:COMMAND @ k=v"  the same with UCI options and search limits after " @ ":
                       nodes=, depth= and movetime= are limits, anything else is
                       an option. Calibrated anchors, for example:
                       "uci:stockfish @ UCI_LimitStrength=true UCI_Elo=1500"
                       "uci:lc0 --weights=maia-1100.pb.gz @ nodes=1"

Examples:
  python bench/referee.py pypassant random --pairs 100
  python bench/referee.py pypassant@../candidate pypassant --sprt --pairs 2000
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import shlex
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import chess
import chess.engine
import chess.pgn

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def public(text: str) -> str:
    """Results get published: paths relative to the repo, and never the home folder."""
    return text.replace(str(HERE.parent) + "/", "").replace(str(Path.home()), "~")


sys.path.insert(0, str(HERE))
from sprt import stats  # noqa: E402

ANCHORS = {
    "random": HERE / "anchors" / "random_mover.py",
    "greedy": HERE / "anchors" / "greedy_capture.py",
}


LIMIT_KEYS = {"nodes": int, "depth": int, "movetime": float}


def engine_settings(spec: str) -> tuple[dict, dict]:
    """UCI options and search limits given after " @ " in a uci: spec."""
    if not spec.startswith("uci:") or " @ " not in spec:
        return {}, {}
    options: dict = {}
    limits: dict = {}
    for item in shlex.split(spec.split(" @ ", 1)[1]):
        key, sep, value = item.partition("=")
        if not sep:
            raise SystemExit(f"expected key=value after ' @ ' in {spec!r}, got {item!r}")
        if key in LIMIT_KEYS:
            limits[key] = LIMIT_KEYS[key](value)
        elif value.lower() in ("true", "false"):
            options[key] = value.lower() == "true"
        else:
            options[key] = int(value) if value.lstrip("-").isdigit() else value
    return options, limits


def search_limit(spec: str, movetime: float) -> chess.engine.Limit:
    """What to send with `go`: the spec's own limits, else --movetime."""
    _, limits = engine_settings(spec)
    if "nodes" in limits or "depth" in limits:
        return chess.engine.Limit(
            nodes=limits.get("nodes"), depth=limits.get("depth"), time=limits.get("movetime")
        )
    return chess.engine.Limit(time=limits.get("movetime", movetime))


def engine_command(spec: str) -> tuple[list[str], dict[str, str]]:
    env = dict(os.environ)
    if spec == "pypassant" or spec.startswith("pypassant@"):
        checkout = Path(spec.split("@", 1)[1]) if "@" in spec else REPO
        env["PYTHONPATH"] = str((checkout / "src").resolve())
        return [sys.executable, "-m", "pypassant"], env
    if spec in ANCHORS:
        return [sys.executable, str(ANCHORS[spec])], env
    if spec.startswith("uci:"):
        return shlex.split(spec[4:].split(" @ ", 1)[0]), env
    raise SystemExit(f"unknown engine spec: {spec}")


def load_openings(path: Path) -> list[list[str]]:
    """One opening per line: moves from the start position, in UCI or SAN."""
    lines = []
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            lines.append(line.split())
    return lines


def apply_opening(board: chess.Board, opening: list[str]) -> None:
    for token in opening:
        try:
            move = chess.Move.from_uci(token)
            if move not in board.legal_moves:
                raise ValueError(token)
            board.push(move)
        except ValueError:
            board.push_san(token)


# --- worker side --------------------------------------------------------------

_ENGINES: dict[str, chess.engine.SimpleEngine] = {}


def _engine(spec: str, max_move_time: float) -> chess.engine.SimpleEngine:
    eng = _ENGINES.get(spec)
    if eng is None:
        cmd, env = engine_command(spec)
        eng = chess.engine.SimpleEngine.popen_uci(cmd, timeout=30, env=env)
        eng.timeout = max_move_time
        options, _ = engine_settings(spec)
        if options:
            eng.configure(options)
        _ENGINES[spec] = eng
    return eng


def _drop_engine(spec: str) -> None:
    eng = _ENGINES.pop(spec, None)
    if eng is not None:
        try:
            eng.close()
        except Exception:
            pass


def play_game(white: str, black: str, opening: list[str], cfg: dict) -> dict:
    board = chess.Board()
    apply_opening(board, opening)
    game = chess.pgn.Game()
    game.headers.update(
        {"Event": "pypassant bench", "White": white, "Black": black, "Opening": " ".join(opening)}
    )
    node = game
    for move in board.move_stack:
        node = node.add_variation(move)
    game_key = object()
    result, termination, forfeit_by = "1/2-1/2", "max plies", None

    while True:
        outcome = board.outcome(claim_draw=True)
        if outcome is not None:
            result, termination = outcome.result(), outcome.termination.name.lower()
            break
        if board.ply() >= cfg["max_plies"]:
            break
        side = board.turn
        spec = white if side == chess.WHITE else black
        start = time.perf_counter()
        try:
            eng = _engine(spec, cfg["max_move_time"])
            played = eng.play(
                board,
                search_limit(spec, cfg["movetime"]),
                game=game_key,
                info=chess.engine.INFO_BASIC,
            )
        except (chess.engine.EngineError, chess.engine.EngineTerminatedError, TimeoutError) as e:
            _drop_engine(spec)
            forfeit_by, termination = side, f"engine failure ({type(e).__name__})"
            break
        elapsed = time.perf_counter() - start
        if elapsed > cfg["max_move_time"]:
            forfeit_by, termination = side, f"time ({elapsed:.2f}s for one move)"
            break
        move = played.move
        if move is None or move not in board.legal_moves:
            forfeit_by, termination = side, f"illegal move ({move})"
            break
        board.push(move)
        node = node.add_variation(move, comment=played.info.get("string", ""))

    if forfeit_by is not None:
        result = "0-1" if forfeit_by == chess.WHITE else "1-0"
    game.headers["Result"] = result
    game.headers["Termination"] = termination
    return {
        "result": result,
        "termination": termination,
        "forfeit": forfeit_by is not None,
        "forfeit_by": None if forfeit_by is None else (white if forfeit_by else black),
        "plies": board.ply(),
        "pgn": str(game),
    }


def play_pair(task: dict) -> dict:
    e1, e2, opening, cfg = task["e1"], task["e2"], task["opening"], task["cfg"]
    a = play_game(e1, e2, opening, cfg)  # e1 has white
    b = play_game(e2, e1, opening, cfg)  # e1 has black
    score_a = {"1-0": 1.0, "0-1": 0.0}.get(a["result"], 0.5)
    score_b = {"0-1": 1.0, "1-0": 0.0}.get(b["result"], 0.5)
    return {
        "index": task["index"],
        "games": [a, b],
        "pair_score": score_a + score_b,
        "e1_scores": [score_a, score_b],
    }


def close_engines() -> None:
    """Quit every engine this process started (needed when playing in-process)."""
    for spec in list(_ENGINES):
        _drop_engine(spec)


# --- referee side ---------------------------------------------------------------


def format_elo(s: dict) -> str:
    if s.get("elo") is None:
        return "n/a" if s.get("score") is None else f"unbounded (score {s['score']:.3f})"
    lo, hi = s["elo_95"]
    lo_txt = "-inf" if lo is None else f"{lo:+.0f}"
    hi_txt = "+inf" if hi is None else f"{hi:+.0f}"
    return f"{s['elo']:+.0f} [{lo_txt}, {hi_txt}]"


def git_commit(path: Path) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except Exception:
        return "unknown"


def run_match(args: argparse.Namespace) -> dict:
    openings = load_openings(Path(args.openings))
    if args.pairs > len(openings) and not args.allow_repeats:
        raise SystemExit(
            f"{args.pairs} pairs but only {len(openings)} openings. pypassant is "
            "deterministic, so a repeated opening replays the same game and fakes "
            "significance. Use more openings, or --allow-repeats for random engines."
        )
    rng = random.Random(args.seed)
    rng.shuffle(openings)
    cfg = {
        "movetime": args.movetime,
        "max_move_time": args.max_move_time,
        "max_plies": args.max_plies,
    }
    tasks = [
        {
            "index": i,
            "e1": args.engine1,
            "e2": args.engine2,
            "opening": openings[i % len(openings)],
            "cfg": cfg,
        }
        for i in range(args.pairs)
    ]
    penta = [0, 0, 0, 0, 0]
    wdl = Counter()
    terminations = Counter()
    forfeits = Counter()
    pgns = []
    current = stats(penta, args.elo0, args.elo1, args.alpha, args.beta)
    started = time.time()

    ctx = mp.get_context("spawn")
    with ctx.Pool(args.concurrency) as pool:
        for done, pair in enumerate(pool.imap_unordered(play_pair, tasks), start=1):
            penta[int(round(pair["pair_score"] * 2))] += 1
            for game, score in zip(pair["games"], pair["e1_scores"], strict=True):
                wdl["W" if score == 1 else "L" if score == 0 else "D"] += 1
                terminations[game["termination"]] += 1
                if game["forfeit"]:
                    forfeits[game["forfeit_by"]] += 1
                pgns.append(game["pgn"])
            current = stats(penta, args.elo0, args.elo1, args.alpha, args.beta)
            if not args.quiet and (done % 10 == 0 or done == len(tasks)):
                print(
                    f"  {done:>5} pairs  W{wdl['W']} D{wdl['D']} L{wdl['L']}  "
                    f"score {current['score']:.3f}  elo {format_elo(current)}"
                    + (f"  llr {current['llr']:+.2f}" if args.sprt else ""),
                    flush=True,
                )
            if args.sprt and current["sprt"] != "running" and done >= args.min_pairs:
                pool.terminate()
                break

    result = {
        "engine1": args.engine1,
        "engine2": args.engine2,
        "commit": git_commit(REPO),
        "seconds": round(time.time() - started, 1),
        "settings": cfg | {"openings": args.openings, "sprt": args.sprt},
        "wdl": dict(wdl),
        "terminations": dict(terminations),
        "forfeits": dict(forfeits),
        "stats": current,
    }
    if args.pgn:
        Path(args.pgn).parent.mkdir(parents=True, exist_ok=True)
        Path(args.pgn).write_text("\n\n".join(pgns) + "\n")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(public(json.dumps(result, indent=2)) + "\n")
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("engine1")
    p.add_argument("engine2")
    p.add_argument("--pairs", type=int, default=100, help="max game pairs (default 100)")
    p.add_argument("--concurrency", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    p.add_argument("--openings", default=str(HERE / "openings" / "balanced.txt"))
    p.add_argument("--allow-repeats", action="store_true", help="allow more pairs than openings")
    p.add_argument("--movetime", type=float, default=0.1, help="seconds sent with `go`")
    p.add_argument(
        "--max-move-time", type=float, default=2.0, help="a move slower than this forfeits the game"
    )
    p.add_argument("--max-plies", type=int, default=400)
    p.add_argument("--sprt", action="store_true", help="stop as soon as the SPRT decides")
    p.add_argument(
        "--min-pairs", type=int, default=50, help="never stop an SPRT before this many pairs"
    )
    p.add_argument("--elo0", type=float, default=0.0)
    p.add_argument("--elo1", type=float, default=10.0)
    p.add_argument("--alpha", type=float, default=0.05)
    p.add_argument("--beta", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--pgn", help="write all games here")
    p.add_argument("--json", help="write the result summary here")
    p.add_argument("--quiet", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> dict:
    args = parse_args(argv)
    if not args.quiet:
        print(
            f"{args.engine1} vs {args.engine2}: up to {args.pairs} pairs, "
            f"{args.concurrency} workers",
            flush=True,
        )
    result = run_match(args)
    if not args.quiet:
        s = result["stats"]
        print(
            f"done in {result['seconds']}s: {result['wdl']}  "
            f"elo {format_elo(s)}  terminations {result['terminations']}"
        )
        if result["forfeits"]:
            print(f"FORFEITS: {result['forfeits']}")
        if args.sprt:
            print(f"SPRT [{args.elo0}, {args.elo1}]: {s['sprt']} (llr {s['llr']})")
    return result


if __name__ == "__main__":
    main()
