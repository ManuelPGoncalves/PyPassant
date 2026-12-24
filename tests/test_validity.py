"""Stricter checks that a rulebook plays fair. tests/test_rules.py reads the code; these
run it. The rulebook must be small, plain Python with no data blobs. It must pick the same
move every time, and be fast enough that no rule is ever cut off by its time budget. A rule
that gets cut off on a slower machine makes the engine play differently there.

They hold for any rulebook, an empty one included.
"""

import ast
import json
import os
import subprocess
import sys
import time

import pytest
from conftest import ROOT, random_positions

from pypassant.runtime.engine import Engine
from pypassant.runtime.loader import MODULE_BUDGET_S, discover, gather
from pypassant.runtime.view import BoardView

RULEBOOK = [ROOT / "src" / "pypassant" / "modules", ROOT / "src" / "pypassant" / "knowledge"]
FILES = sorted(
    p
    for folder in RULEBOOK
    for p in folder.rglob("*")
    if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"
)
SOURCES = [p for p in FILES if p.suffix == ".py"]

MAX_FILE_BYTES = 64 * 1024
MAX_STRING = 4000  # characters: room for a long docstring, not for an encoded blob
MAX_BYTES = 256
MAX_NUMBERS = 2000  # numeric literals in one file: piece-square tables fit, a network doesn't

#: Half the budget: a rule this close to being cut off would be cut off on slower hardware.
RULE_LIMIT_S = MODULE_BUDGET_S / 2
#: The swarm judge's limits for a whole move.
MOVE_MEAN_S, MOVE_MAX_S = 0.1, 1.0


def _name(path):
    return str(path.relative_to(ROOT / "src" / "pypassant"))


def test_rulebook_holds_only_python_source():
    others = [_name(p) for p in FILES if p.suffix != ".py"]
    assert others == [], "the rulebook is Python source only: no data files, weights or binaries"


@pytest.mark.parametrize("path", SOURCES, ids=_name)
def test_rulebook_file_is_small_and_carries_no_blobs(path):
    size = path.stat().st_size
    assert size <= MAX_FILE_BYTES, f"{size} bytes; split it, or move data out of the rulebook"
    numbers = 0
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.Constant):
            continue
        value = node.value
        if isinstance(value, str):
            assert len(value) <= MAX_STRING, f"line {node.lineno}: a {len(value)}-character string"
        elif isinstance(value, bytes):
            assert len(value) <= MAX_BYTES, f"line {node.lineno}: {len(value)} bytes of data"
        elif isinstance(value, int | float | complex) and not isinstance(value, bool):
            numbers += 1
    assert numbers <= MAX_NUMBERS, f"{numbers} numbers: that reads like weights, not rules"


PLAY = """
import json, sys
import chess
from pypassant.runtime.engine import Engine
engine = Engine()
print(json.dumps({fen: engine.choose(chess.Board(fen)).move.uci() for fen in json.load(sys.stdin)}))
"""


def _play_in_a_new_process(fens, hash_seed):
    path = os.pathsep.join(filter(None, [str(ROOT / "src"), os.environ.get("PYTHONPATH")]))
    env = {**os.environ, "PYTHONHASHSEED": str(hash_seed), "PYTHONPATH": path}
    done = subprocess.run(
        [sys.executable, "-c", PLAY],
        input=json.dumps(fens),
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def test_same_move_whatever_the_hash_seed_or_what_came_before():
    # Two processes with different string hashing see the positions in opposite orders,
    # so a rule that iterates a set of strings, or keeps state between moves, shows up.
    fens = list(dict.fromkeys(b.fen() for b in random_positions(150, seed=4242)))
    first = _play_in_a_new_process(fens, hash_seed=0)
    second = _play_in_a_new_process(fens[::-1], hash_seed=12345)
    differ = [fen for fen in fens if first[fen] != second[fen]]
    assert not differ, (
        f"{len(differ)} of {len(fens)} positions got two different moves, for example "
        f"{differ[0]}: {first[differ[0]]} and {second[differ[0]]}"
    )


def _time_once(rule, board):
    start = time.perf_counter()
    list(rule.propose(BoardView(board.copy())) or ())
    return time.perf_counter() - start


def test_no_rule_comes_near_its_time_budget():
    rules, _ = discover()
    worst = {}
    for board in random_positions(200, seed=99):
        _, report = gather(BoardView(board.copy()), rules)
        assert not report.errors, (board.fen(), report.errors)
        assert not report.rejected, (board.fen(), report.rejected)
        for name, seconds in report.timings.items():
            if seconds > worst.get(name, (0.0, None))[0]:
                worst[name] = (seconds, board)
    slow = {}
    for rule in rules:
        seconds, board = worst.get(rule.name, (0.0, None))
        if seconds > RULE_LIMIT_S:
            # One slow call can be the machine, not the rule: time it again before blaming it.
            again = min(_time_once(rule, board) for _ in range(3))
            if again > RULE_LIMIT_S:
                slow[rule.name] = f"{again * 1000:.0f} ms in {board.fen()}"
    assert not slow, (
        f"over {RULE_LIMIT_S * 1000:.0f} ms, half the {MODULE_BUDGET_S * 1000:.0f} ms budget: "
        f"{slow}"
    )


def test_a_move_is_quick_enough_for_the_judge():
    engine = Engine()
    times = []
    for board in random_positions(150, seed=7):
        start = time.perf_counter()
        engine.choose(board)
        times.append(time.perf_counter() - start)
    mean = sum(times) / len(times)
    assert mean <= MOVE_MEAN_S, f"{mean * 1000:.0f} ms a move on average (limit 100 ms)"
    assert max(times) <= MOVE_MAX_S, f"{max(times) * 1000:.0f} ms for one move (limit 1 s)"
