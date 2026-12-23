"""Curated positions: the minimum every version of the rulebook must get right."""

import chess
import pytest

from pypassant.runtime.view import BoardView

pytestmark = pytest.mark.seeded


def play(engine, fen: str) -> tuple[chess.Board, chess.Move]:
    board = chess.Board(fen)
    assert board.is_valid(), fen
    return board, engine.choose(board).move


@pytest.mark.parametrize(
    "fen",
    [
        "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1",  # back-rank mate
        "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4",  # Scholar's mate
        "7k/8/6K1/8/8/8/8/5Q2 w - - 0 1",  # KQK: mate, not stalemate
        "r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1",  # black mates too
    ],
)
def test_mates_in_one(engine, fen):
    board, move = play(engine, fen)
    board.push(move)
    assert board.is_checkmate()


def test_takes_a_hanging_queen(engine):
    board, move = play(engine, "4k3/8/8/3q4/8/4N3/8/4K3 w - - 0 1")
    assert move == chess.Move.from_uci("e3d5")


def test_takes_the_bigger_piece(engine):
    # Knight on e5 can take an undefended rook (d7) or an undefended pawn (f7).
    board, move = play(engine, "4k3/3r1p2/8/4N3/8/8/8/4K3 w - - 0 1")
    assert move == chess.Move.from_uci("e5d7")


def test_does_not_leave_its_queen_en_prise(engine):
    board, move = play(engine, "7k/8/8/8/2p5/1p1Q4/8/4K3 w - - 0 1")
    board.push(move)
    queen = board.pieces(chess.QUEEN, chess.WHITE).pop()
    assert BoardView(board).exchange_value(queen) == 0


def test_does_not_capture_a_defended_pawn_with_the_queen(engine):
    board, move = play(engine, "4k3/8/4p3/3p4/8/8/8/3QK3 w - - 0 1")
    assert move != chess.Move.from_uci("d1d5")


def test_avoids_stalemate_when_winning(engine):
    # Qf7 would be stalemate; there are no mates in one here (king on h8, ours on f6).
    board, move = play(engine, "7k/8/5K2/8/8/8/8/6Q1 w - - 0 1")
    board.push(move)
    assert not board.is_stalemate()


def test_plays_book_from_the_start(engine):
    # The head-start line's opening book. Other rulebooks may have none.
    pytest.importorskip("pypassant.knowledge.openings")
    decision = engine.choose(chess.Board())
    assert decision.module == "opening_book"
