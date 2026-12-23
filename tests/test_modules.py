import chess
import pytest
from conftest import random_positions

from pypassant.runtime.loader import discover, gather
from pypassant.runtime.view import BoardView

POSITIONS = random_positions(300)
RULES, ARBITER = discover()


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.name)
def test_rule_proposes_only_legal_moves_and_never_crashes(rule):
    for board in POSITIONS:
        view = BoardView(board.copy())
        for p in rule.propose(view) or ():
            assert p.move in board.legal_moves, (rule.name, board.fen(), p)
            assert isinstance(p.priority, int)
            assert p.reason


@pytest.mark.seeded
def test_engine_never_falls_back(engine):
    for board in POSITIONS:
        decision = engine.choose(board)
        assert not decision.fallback, (board.fen(), decision.arbiter_error)
        assert not decision.report.errors, decision.report.errors
        assert not decision.report.rejected, decision.report.rejected
        assert decision.move in board.legal_moves


@pytest.mark.seeded
def test_every_position_gets_proposals():
    for board in POSITIONS:
        proposals, _ = gather(BoardView(board.copy()), RULES)
        assert proposals, board.fen()


def test_opening_lines_are_legal():
    # The head-start line's opening book. Other rulebooks may have none.
    openings = pytest.importorskip("pypassant.knowledge.openings")
    BOOK, LINES = openings.BOOK, openings.LINES

    for line in LINES:
        board = chess.Board()
        for uci in line.split():
            move = chess.Move.from_uci(uci)
            assert move in board.legal_moves, (line, uci, board.fen())
            board.push(move)
    assert BOOK[()]  # the book has first moves
