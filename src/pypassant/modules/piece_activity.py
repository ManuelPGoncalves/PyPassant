"""Piece activity: a knight, bishop or rook that gets more squares to move to after
this move is a small plus. Squares our own pieces stand on do not count."""

import chess

from pypassant.runtime.protocol import Proposal

LANE = "positional"

ACTIVE_PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK)
POINTS_PER_SQUARE = 2
MAX_BONUS = 10


def mobility(view, square: chess.Square, us: chess.Color) -> int:
    """Squares a piece standing on `square` attacks, not counting our own pieces."""
    return sum(1 for target in view.attacks(square) if view.color_at(target) != us)


def propose(view):
    us = view.turn
    for move in view.legal_moves:
        piece = view.piece_type_at(move.from_square)
        if piece not in ACTIVE_PIECES:
            continue
        before = mobility(view, move.from_square, us)
        after = mobility(view.after(move), move.to_square, us)
        gain = after - before
        if gain > 0:
            bonus = min(MAX_BONUS, POINTS_PER_SQUARE * gain)
            name = chess.piece_name(piece)
            yield Proposal(
                move,
                bonus,
                f"{view.san(move)} gives the {name} {gain} more squares to move to",
            )
