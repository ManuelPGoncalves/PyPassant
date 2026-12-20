"""If one of our pieces is attacked and would be lost, move it somewhere safe."""

import chess

from pypassant.modules._helpers import piece_name
from pypassant.runtime.protocol import Proposal

LANE = "tactics"


def propose(view):
    us, them = view.turn, not view.turn
    for square, piece in view.piece_map().items():
        if piece.color != us or piece.piece_type == chess.KING:
            continue
        threat = view.exchange_value(square, by=them)
        if threat <= 0:
            continue
        name = piece_name(view, square)
        for move in view.legal_moves:
            if move.from_square != square:
                continue
            if view.after(move).exchange_value(move.to_square) == 0:
                yield Proposal(
                    move,
                    10,
                    f"{view.san(move)} saves the {name} on {chess.square_name(square)}",
                )
