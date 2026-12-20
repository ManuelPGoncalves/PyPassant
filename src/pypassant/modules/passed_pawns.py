"""Push passed pawns, harder the closer they are to queening and in endgames."""

import chess

from pypassant.modules._helpers import is_endgame, is_passed_pawn, relative_rank
from pypassant.runtime.protocol import Proposal

LANE = "pawns"


def propose(view):
    us = view.turn
    endgame = is_endgame(view)
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) != chess.PAWN or view.is_capture(move):
            continue
        if move.promotion:
            continue  # promote.py handles these
        if not is_passed_pawn(view, move.from_square, us):
            continue
        rank = relative_rank(move.to_square, us)
        priority = 8 * rank if endgame else 3 * rank
        yield Proposal(move, priority, f"{view.san(move)} pushes a passed pawn")
