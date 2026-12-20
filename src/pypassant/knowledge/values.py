"""Piece values (centipawns) used by the rulebook."""

import chess

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

CENTER = (chess.D4, chess.E4, chess.D5, chess.E5)
