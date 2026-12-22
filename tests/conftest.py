import random
from pathlib import Path

import chess
import pytest

from pypassant.runtime.engine import Engine

#: The zero line starts from an empty rulebook. Tests that assume the hand-written
#: seed's rules carry the `seeded` marker and are skipped there.
ROOT = Path(__file__).resolve().parents[1]
ZERO_LINE = (ROOT / ".zero-line").exists()


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "seeded: needs the hand-written seed's rules; skipped on the zero line"
    )


def pytest_collection_modifyitems(config, items):
    if not ZERO_LINE:
        return
    skip = pytest.mark.skip(reason="assumes the seed's rules; this is the zero line")
    for item in items:
        if "seeded" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def engine():
    return Engine()


def random_positions(n: int, seed: int = 1234, max_plies: int = 120) -> list[chess.Board]:
    """Positions from random playouts: a cheap source of varied, legal positions."""
    rng = random.Random(seed)
    boards = []
    while len(boards) < n:
        board = chess.Board()
        for _ in range(rng.randint(0, max_plies)):
            moves = list(board.legal_moves)
            if not moves:
                break
            board.push(rng.choice(moves))
        if not board.is_game_over():
            boards.append(board)
    return boards
