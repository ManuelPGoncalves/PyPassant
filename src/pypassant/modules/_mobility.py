"""Room to move: how many safe squares our pieces reach compared with theirs.

A knight in a corner and a bishop shut in behind its own pawns are weak whatever the
material says. The rulebook counts the room only for the piece that moves (``activity``);
it does not see a move that also frees a bishop behind it, boxes in an enemy piece, or
gives the opponent a pawn to kick our knight with. This counts it for every piece.

A square counts when the piece attacks it, none of its own pieces stand on it and no
enemy pawn attacks it. Knights and bishops are worth the most per square, then rooks,
then the queen, which reaches squares everywhere and so says little. Pawns and kings
are left out. The numbers are rough hand-set weights, not fitted.

``balance(view, us)`` is our room minus theirs, in weighted squares. It works on any view,
so the arbiter compares the position now with the position after each candidate move.
"""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

#: Weight of one safe square, by piece type.
WEIGHTS = {chess.KNIGHT: 4, chess.BISHOP: 4, chess.ROOK: 2, chess.QUEEN: 1}


def _pawn_attacks(view: BoardView, color: chess.Color) -> int:
    """Every square a pawn of `color` attacks, as a bitboard."""
    mask = 0
    for square in view.pieces(chess.PAWN, color):
        mask |= chess.BB_PAWN_ATTACKS[color][square]
    return mask


def room(view: BoardView, color: chess.Color) -> int:
    """Weighted count of the safe squares the pieces of `color` reach."""
    blocked = view.occupied_by(color).mask | _pawn_attacks(view, not color)
    total = 0
    for piece_type, weight in WEIGHTS.items():
        for square in view.pieces(piece_type, color):
            total += weight * chess.popcount(view.attacks(square).mask & ~blocked)
    return total


def balance(view: BoardView, us: chess.Color) -> int:
    """Our room minus theirs."""
    return room(view, us) - room(view, not us)
