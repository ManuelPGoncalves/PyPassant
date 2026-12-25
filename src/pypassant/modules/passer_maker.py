"""Endgame rule: make a passed pawn, or trade off theirs, with a pawn move.

``passed_pawns`` pushes a pawn that is already passed. No rule sees the step before
that: a pawn push past the last enemy pawn that could stop it, or a pawn trade that
leaves one of our pawns passed or removes one of theirs. In an ending a passed pawn
is often the whole game, so such a move should beat a quiet king or rook move.

The gain is the change in passed-pawn worth (ours minus theirs, see ``_passers``)
that the move makes. A pawn move gaining at least MIN_GAIN is proposed at
BASE + gain / 4, at most CAP. Nothing is proposed when

* a queen is on the board (passers matter most once the queens are gone),
* the pawn is already passed and simply steps forward (``passed_pawns`` does that),
* the move promotes (``passed_pawns`` again), loses material (see < 0) or stalemates.

Priorities 45 to 70 sit above the quiet tiers, ``king_hunt`` (28) and most of
``activity``, and below every passed-pawn push (75+) and every save of a piece (100).
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.modules import _passers
from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "endgames"

BASE = 45
CAP = 70
#: Least change in passed-pawn worth worth a proposal: a passer on its 4th rank.
MIN_GAIN = 20


def _en_passant_bait(view: BoardView, move: chess.Move, us: chess.Color) -> bool:
    """True for a double step that lands beside an enemy pawn, which takes it en passant."""
    if abs(chess.square_rank(move.to_square) - chess.square_rank(move.from_square)) != 2:
        return False
    for beside in (move.to_square - 1, move.to_square + 1):
        if chess.square_rank(beside) != chess.square_rank(move.to_square):
            continue  # off the edge of the board
        piece = view.piece_at(beside)
        if piece is not None and piece.piece_type == chess.PAWN and piece.color != us:
            return True
    return False


def propose(view: BoardView) -> Iterator[Proposal]:
    if view.pieces(chess.QUEEN, chess.WHITE) or view.pieces(chess.QUEEN, chess.BLACK):
        return
    us = view.turn
    before = _passers.balance(view, us)
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) != chess.PAWN or move.promotion:
            continue
        capture = view.is_capture(move)
        if not capture and _passers.is_passed(view, move.from_square, us):
            continue  # an existing passer stepping forward: passed_pawns' job
        if _en_passant_bait(view, move, us):
            continue
        if view.see(move) < 0:
            continue
        after = view.after(move)
        gain = _passers.balance(after, us) - before
        if gain < MIN_GAIN or after.is_stalemate():
            continue
        name = chess.square_name(move.to_square)
        reason = (
            f"take on {name} with the pawn: it leaves us better passed pawns than theirs"
            if capture
            else f"push the pawn to {name}, which makes it a passed pawn"
        )
        yield Proposal(move, min(CAP, BASE + gain // 4), reason)
