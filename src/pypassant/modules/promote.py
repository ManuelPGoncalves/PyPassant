"""If a pawn can promote to a queen, consider it."""

import chess

from pypassant.runtime.protocol import Proposal

LANE = "endgames"


def propose(view):
    for move in view.legal_moves:
        if move.promotion == chess.QUEEN:
            yield Proposal(move, 50, f"{view.san(move)} promotes to a queen")
