"""In the opening: put pawns in the center."""

import chess

from pypassant.runtime.protocol import Proposal

LANE = "openings"

OPENING_MOVES = 10
CENTER_TARGETS = {
    chess.WHITE: {chess.D4: 35, chess.E4: 35, chess.C4: 20, chess.D3: 10, chess.E3: 10},
    chess.BLACK: {chess.D5: 35, chess.E5: 35, chess.C5: 20, chess.D6: 10, chess.E6: 10},
}


def propose(view):
    if view.fullmove_number > OPENING_MOVES:
        return
    targets = CENTER_TARGETS[view.turn]
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) != chess.PAWN or view.is_capture(move):
            continue
        bonus = targets.get(move.to_square)
        if bonus:
            yield Proposal(move, bonus, f"{view.san(move)} takes the center")
