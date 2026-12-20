"""In the opening: castle, and bring knights and bishops off the back rank."""

import chess

from pypassant.modules._helpers import relative_rank
from pypassant.runtime.protocol import Proposal

LANE = "openings"

OPENING_MOVES = 15
GOOD_KNIGHT_SQUARES = {
    chess.WHITE: {chess.C3, chess.F3, chess.D2, chess.E2},
    chess.BLACK: {chess.C6, chess.F6, chess.D7, chess.E7},
}


def propose(view):
    if view.fullmove_number > OPENING_MOVES:
        return
    us = view.turn
    for move in view.legal_moves:
        if view.is_castling(move):
            side = "kingside" if chess.square_file(move.to_square) > 4 else "queenside"
            yield Proposal(move, 45, f"{view.san(move)} castles {side}")
            continue
        piece = view.piece_type_at(move.from_square)
        if relative_rank(move.from_square, us) != 0:
            continue
        if piece == chess.KNIGHT:
            if move.to_square in GOOD_KNIGHT_SQUARES[us]:
                yield Proposal(move, 30, f"{view.san(move)} develops a knight")
        elif piece == chess.BISHOP:
            if chess.square_file(move.to_square) not in (0, 7):
                yield Proposal(move, 25, f"{view.san(move)} develops a bishop")
