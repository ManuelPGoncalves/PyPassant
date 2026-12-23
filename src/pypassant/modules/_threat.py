"""Threats: a quiet move that attacks something we would win is worth a little more.

The rulebook prices a threat in only two places: ``pawn_tempo`` (a pawn push that attacks
a piece) and ``double_attack`` (two targets at once). Any other quiet move that newly
attacks an undefended pawn, or a piece worth more than its attacker, gets nothing for
it, although the opponent must now spend their move on it.

A threat counts only when the static exchange says we would come out ahead, and only
when it is new (the move adds to what we could already win). A move that leaves the
moved piece itself losing material makes no threat: the opponent just takes it.

``bonus(view, move)`` is a few points, capped, so it breaks ties between quiet moves
and never overturns a tactic.
"""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

#: Centipawns of threatened material per point of bonus.
DIVISOR = 16
#: The most points a threat can add.
CAP = 12


def best(view: BoardView, us: chess.Color) -> int:
    """Most material `us` would win by starting a capture on one enemy piece (not the king)."""
    most = 0
    for square, piece in view.piece_map().items():
        if piece.color == us or piece.piece_type == chess.KING:
            continue
        if view.is_attacked_by(us, square):
            most = max(most, view.exchange_value(square, by=us))
    return most


def bonus(view: BoardView, move: chess.Move) -> int:
    """Points for the new threat `move` makes, 0 if it makes none."""
    us = view.turn
    after = view.after(move)
    if after.is_checkmate():
        return 0
    if after.exchange_value(move.to_square, by=not us) > 0:
        return 0  # the piece that moved is simply taken
    new = best(after, us) - best(view, us)
    return min(CAP, max(0, new) // DIVISOR)
