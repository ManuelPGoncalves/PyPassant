"""Always have something to say: every legal move, with a small bonus for
moves that bring a piece closer to the center."""

import chess

from pypassant.modules._helpers import center_distance
from pypassant.runtime.protocol import Proposal

LANE = "steward"


def propose(view):
    for move in view.legal_moves:
        piece = view.piece_type_at(move.from_square)
        gain = center_distance(move.from_square) - center_distance(move.to_square)
        if piece in (chess.KING, chess.QUEEN):
            gain = min(gain, 0)  # no bonus for marching the king or queen forward
        yield Proposal(move, max(0, gain), f"{view.san(move)}: no rule fired, safest quiet move")
