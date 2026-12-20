import chess
import pytest

from pypassant.runtime.engine import Engine
from pypassant.runtime.loader import RuleModule, discover
from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView, LookaheadError


def test_after_view_cannot_look_further():
    view = BoardView(chess.Board())
    after = view.after(chess.Move.from_uci("e2e4"))
    assert not after.is_root
    with pytest.raises(LookaheadError):
        after.after(chess.Move.from_uci("e7e5"))
    with pytest.raises(LookaheadError):
        _ = after.legal_moves
    with pytest.raises(LookaheadError):
        after.see(chess.Move.from_uci("e7e5"))


def test_after_rejects_illegal_moves():
    view = BoardView(chess.Board())
    with pytest.raises(ValueError):
        view.after(chess.Move.from_uci("e2e5"))


def test_after_does_not_touch_the_root_position():
    board = chess.Board()
    view = BoardView(board)
    view.after(chess.Move.from_uci("e2e4"))
    assert board.fen() == chess.STARTING_FEN
    assert view.fen() == chess.STARTING_FEN


def test_see_simple_exchanges():
    # Knight takes an undefended pawn.
    view = BoardView(chess.Board("4k3/8/8/3p4/8/4N3/8/4K3 w - - 0 1"))
    assert view.see(chess.Move.from_uci("e3d5")) == 100
    # Queen takes a pawn defended by a pawn: loses the queen for a pawn.
    view = BoardView(chess.Board("4k3/8/4p3/3p4/8/8/8/3QK3 w - - 0 1"))
    assert view.see(chess.Move.from_uci("d1d5")) == 100 - 900


def test_see_respects_xrays():
    # Rook takes a pawn defended by a rook, backed up by a second rook (x-ray).
    view = BoardView(chess.Board("3rk3/8/8/3p4/8/8/3R4/3RK3 w - - 0 1"))
    assert view.see(chess.Move.from_uci("d2d5")) == 100


def test_exchange_value_for_the_side_not_to_move():
    # Black to move; white's undefended knight on d5 is attacked by black's pawn on e6.
    view = BoardView(chess.Board("4k3/8/4p3/3N4/8/8/8/4K3 b - - 0 1"))
    assert view.exchange_value(chess.D5) == 320
    assert view.exchange_value(chess.D5, by=chess.WHITE) == 0  # own piece


def test_discover_finds_rules_and_arbiter():
    rules, arbiter = discover()
    names = [r.name for r in rules]
    assert "mate_in_one" in names
    assert "arbiter" not in names
    assert not any(n.startswith("_") for n in names)
    assert callable(arbiter.choose)


class _BrokenArbiter:
    @staticmethod
    def choose(view, proposals):
        raise RuntimeError("boom")


class _IllegalArbiter:
    @staticmethod
    def choose(view, proposals):
        return Proposal(chess.Move.from_uci("a1a8"), 1, "nonsense", "bad")


@pytest.mark.parametrize("arbiter", [_BrokenArbiter, _IllegalArbiter])
def test_fallback_when_the_arbiter_fails(arbiter):
    engine = Engine(modules=[], arbiter=arbiter)
    decision = engine.choose(chess.Board())
    assert decision.fallback
    assert decision.module == "runtime"
    assert decision.move in chess.Board().legal_moves


def test_bad_modules_are_contained():
    def crashes(view):
        raise RuntimeError("boom")

    def illegal(view):
        return [Proposal(chess.Move.from_uci("e2e5"), 5, "illegal")]

    def fine(view):
        return [Proposal(chess.Move.from_uci("e2e4"), 5, "fine")]

    _, arbiter = discover()
    engine = Engine(
        modules=[
            RuleModule("crashes", crashes),
            RuleModule("illegal", illegal),
            RuleModule("fine", fine),
        ],
        arbiter=arbiter,
    )
    decision = engine.choose(chess.Board())
    assert decision.move == chess.Move.from_uci("e2e4")
    assert decision.module == "fine"
    assert "crashes" in decision.report.errors
    assert decision.report.rejected
