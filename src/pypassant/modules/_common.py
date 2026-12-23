"""Static look-ahead helpers the rules share: material balance and what can be won."""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
}


def balance(view: BoardView, us: chess.Color) -> int:
    """Our material minus theirs, in centipawns."""
    return view.material(us) - view.material(not us)


def activity(view: BoardView, us: chess.Color) -> int:
    """Squares attacked by our pieces in total."""
    return sum(len(view.attacks(square)) for square in view.occupied_by(us))


def most_lost(view: BoardView, us: chess.Color) -> int:
    """The most the opponent wins by capturing one of our pieces, if they move in `view`."""
    worst = 0
    for square in view.occupied_by(us):
        if view.is_attacked_by(not us, square):
            worst = max(worst, view.exchange_value(square, by=not us))
    return worst


def threat(view: BoardView, us: chess.Color) -> int:
    """The most `us` could win from an enemy piece (king excluded) on its next move."""
    best = 0
    for square in view.occupied_by(not us):
        if view.piece_type_at(square) != chess.KING and view.is_attacked_by(us, square):
            best = max(best, view.exchange_value(square, by=us))
    return best
