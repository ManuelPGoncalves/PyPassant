import random

import chess
import pytest

from pypassant.runtime.engine import Engine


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
