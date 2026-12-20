"""Quiet moves: make our knights, bishops and rooks more active, and the
opponent's less so.

We count the squares our knights, bishops and rooks attack (squares holding
our own pieces do not count), and do the same for the opponent, before and
after each candidate move. The net gain is the priority, one point per square,
capped. Queens, kings and pawns are left out on purpose: counting the queen
would send her out early, and the king is handled by other rules.
"""

import chess

from pypassant.runtime.protocol import Proposal

LANE = "positional"

ACTIVE_PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK)
MIN_GAIN = 2
CAP = 8


def _mobility(view, color):
    """Squares that `color`'s knights, bishops and rooks attack, excluding its own pieces."""
    own = view.occupied_by(color)
    total = 0
    for piece_type in ACTIVE_PIECES:
        for square in view.pieces(piece_type, color):
            total += len(view.attacks(square) & ~own)
    return total


def propose(view):
    us, them = view.turn, not view.turn
    before_us = _mobility(view, us)
    before_them = _mobility(view, them)
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) == chess.KING:
            continue
        after = view.after(move)
        gain = (_mobility(after, us) - before_us) - (_mobility(after, them) - before_them)
        if gain >= MIN_GAIN:
            yield Proposal(
                move,
                min(CAP, gain),
                f"{view.san(move)} makes our pieces more active (+{gain} squares, net)",
            )
