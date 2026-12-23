from pathlib import Path

import chess
import pytest

import pypassant.modules
from pypassant.runtime import default_arbiter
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


@pytest.mark.seeded
def test_discover_finds_rules_and_arbiter():
    rules, arbiter = discover()
    names = [r.name for r in rules]
    files = Path(pypassant.modules.__file__).parent
    assert names and all((files / f"{n}.py").exists() for n in names)
    assert "arbiter" not in names
    assert not any(n.startswith("_") for n in names)
    assert callable(arbiter.choose)


def test_empty_rulebook_is_a_random_but_repeatable_mover(tmp_path, monkeypatch):
    (tmp_path / "emptyrules").mkdir()
    (tmp_path / "emptyrules" / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    rules, arbiter = discover("emptyrules")
    assert rules == [] and arbiter is default_arbiter

    engine = Engine("emptyrules")
    first = engine.choose(chess.Board())
    assert first.fallback and first.module == "runtime"
    assert "no rule proposed" in first.reason
    assert engine.choose(chess.Board()).move == first.move  # same position, same move

    # Across positions it is not stuck on one fixed choice (such as the first legal move).
    board, picks = chess.Board(), set()
    for _ in range(12):
        move = engine.choose(board).move
        picks.add(move == sorted(board.legal_moves, key=lambda m: m.uci())[0])
        board.push(move)
    assert picks == {True, False}


def test_default_arbiter_plays_the_highest_priority_first_on_ties():
    e4, d4, c4 = (chess.Move.from_uci(m) for m in ("e2e4", "d2d4", "c2c4"))
    proposals = [Proposal(c4, 1, "c4"), Proposal(e4, 7, "e4"), Proposal(d4, 7, "d4")]
    assert default_arbiter.choose(BoardView(chess.Board()), proposals).move == e4
    assert default_arbiter.choose(BoardView(chess.Board()), []) is None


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


# -- the speedups in view.py must not change a single answer ---------------------------


def _see_gain_reference(board: chess.Board, square: chess.Square) -> int:
    """The original, straightforward static exchange: every legal capture, cheapest
    first, played out on the board. view._see_gain must always agree with it."""
    from pypassant.runtime.view import SEE_VALUES

    target = board.piece_at(square)
    if target is None or target.color == board.turn or target.piece_type == chess.KING:
        return 0
    captures = list(board.generate_legal_captures(to_mask=chess.BB_SQUARES[square]))
    if not captures:
        return 0
    move = min(
        captures,
        key=lambda m: (SEE_VALUES[board.piece_type_at(m.from_square)], -(m.promotion or 0)),
    )
    gain = SEE_VALUES[target.piece_type]
    if move.promotion:
        gain += SEE_VALUES[move.promotion] - SEE_VALUES[chess.PAWN]
    board.push(move)
    try:
        gain -= _see_gain_reference(board, square)
    finally:
        board.pop()
    return max(0, gain)


def test_fast_exchange_matches_the_reference():
    from conftest import random_positions

    from pypassant.runtime.view import _see_gain

    checked = 0
    for board in random_positions(250, seed=77):
        for side in (chess.WHITE, chess.BLACK):
            scratch = board.copy(stack=False)
            if scratch.turn != side:
                scratch.turn, scratch.ep_square = side, None
            for square in chess.SQUARES:
                assert _see_gain(scratch, square) == _see_gain_reference(scratch, square), (
                    scratch.fen(),
                    chess.square_name(square),
                )
                checked += 1
    assert checked == 250 * 2 * 64


def test_after_views_keep_repetitions_and_history():
    import random

    rng = random.Random(5)
    for _ in range(60):
        board = chess.Board()
        # Shuffle knights back and forth between real moves, so repetitions happen.
        for ply in range(rng.randint(10, 90)):
            moves = list(board.legal_moves)
            if not moves:
                break
            knights = [m for m in moves if board.piece_type_at(m.from_square) == chess.KNIGHT]
            pool = knights if knights and ply % 3 else moves
            board.push(rng.choice(pool))
        if board.is_game_over():
            continue
        view = BoardView(board)
        for move in view.legal_moves:
            full = board.copy()
            full.push(move)
            after = view.after(move)
            for count in (2, 3):
                assert after.is_repetition(count) == full.is_repetition(count)
            assert after.moves_played() == tuple(m.uci() for m in full.move_stack)
            assert after.root_fen() == full.root().fen()
