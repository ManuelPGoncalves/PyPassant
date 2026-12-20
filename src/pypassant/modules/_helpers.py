"""Shared helpers for rule modules (not a rule itself: the name starts with _)."""

from __future__ import annotations

import chess

from pypassant.knowledge.values import CENTER, PIECE_VALUES
from pypassant.runtime.view import BoardView

NON_PAWN = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def material(view: BoardView, color: chess.Color) -> int:
    return sum(PIECE_VALUES[pt] * len(view.pieces(pt, color)) for pt in PIECE_VALUES)


def material_balance(view: BoardView, color: chess.Color) -> int:
    """Our material minus theirs, in centipawns."""
    return material(view, color) - material(view, not color)


def non_pawn_material(view: BoardView, color: chess.Color) -> int:
    return sum(PIECE_VALUES[pt] * len(view.pieces(pt, color)) for pt in NON_PAWN)


def is_endgame(view: BoardView) -> bool:
    return (
        non_pawn_material(view, chess.WHITE) <= 1300
        and non_pawn_material(view, chess.BLACK) <= 1300
    )


def relative_rank(square: chess.Square, color: chess.Color) -> int:
    """0 = own back rank, 7 = promotion rank."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def center_distance(square: chess.Square) -> int:
    """Manhattan distance to the nearest of the four center squares (0..6)."""
    return min(chess.square_manhattan_distance(square, c) for c in CENTER)


def is_passed_pawn(view: BoardView, square: chess.Square, color: chess.Color) -> bool:
    """No enemy pawn ahead of this pawn on its file or the adjacent files."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    for enemy in view.pieces(chess.PAWN, not color):
        ef, er = chess.square_file(enemy), chess.square_rank(enemy)
        if abs(ef - file) <= 1:
            if color == chess.WHITE and er > rank:
                return False
            if color == chess.BLACK and er < rank:
                return False
    return True


def hanging_risk(after: BoardView, color: chess.Color) -> tuple[int, chess.Square | None]:
    """In a position where the opponent is to move, the most material they can
    win on a single square by capturing one of `color`'s pieces."""
    worst, worst_sq = 0, None
    for square, piece in after.piece_map().items():
        if piece.color != color or piece.piece_type == chess.KING:
            continue
        if not after.is_attacked_by(not color, square):
            continue
        loss = after.exchange_value(square)
        if loss > worst:
            worst, worst_sq = loss, square
    return worst, worst_sq


def piece_name(view: BoardView, square: chess.Square) -> str:
    piece = view.piece_at(square)
    return chess.piece_name(piece.piece_type) if piece else "piece"
