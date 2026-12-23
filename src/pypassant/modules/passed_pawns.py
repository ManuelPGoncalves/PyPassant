"""Endgame rule: promote pawns, and push safe passed pawns toward promotion.

A pawn is *passed* when no enemy pawn stands in front of it on its own file or
on a neighbouring file. A queen promotion gets the top priority here (it is the
biggest gain on the board), as long as the new queen is not lost at once.
Otherwise a passed pawn that can step forward safely is pushed, and the closer
it is to promotion the higher the priority. Moves that stalemate the enemy are
never proposed, because a stalemate is a draw.
"""

from __future__ import annotations

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

#: Queen promotion that the enemy cannot take back for free.
PROMOTE_PRIORITY = 800
#: A passed-pawn push scores this plus 15 per rank the pawn has reached (at most
#: 150), so it stays below the priority of winning material outright.
PUSH_BASE = 60
LANE = "endgames"


def _is_passed(view: BoardView, square: chess.Square, color: chess.Color) -> bool:
    """True if no enemy pawn can block or capture this pawn on its way forward."""
    file = chess.square_file(square)
    rank = chess.square_rank(square)
    for enemy in view.pieces(chess.PAWN, not color):
        if abs(chess.square_file(enemy) - file) > 1:
            continue
        enemy_rank = chess.square_rank(enemy)
        ahead = enemy_rank > rank if color == chess.WHITE else enemy_rank < rank
        if ahead:
            return False
    return True


def _progress(square: chess.Square, color: chess.Color) -> int:
    """Ranks gained from the side's own back rank: 1 on the 2nd rank, 7 on the 8th."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def propose(view: BoardView):
    us = view.turn
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) != chess.PAWN:
            continue
        name = chess.square_name(move.to_square)

        if move.promotion:
            if move.promotion != chess.QUEEN or view.see(move) < 0:
                continue
            if view.after(move).is_stalemate():
                continue
            yield Proposal(
                move, PROMOTE_PRIORITY, f"promote a pawn to a queen on {name}"
            )
            continue

        # Captures (diagonal moves, en passant) are left to the capture rules.
        if chess.square_file(move.from_square) != chess.square_file(move.to_square):
            continue
        if not _is_passed(view, move.from_square, us):
            continue
        if view.see(move) < 0 or view.after(move).is_stalemate():
            continue
        priority = PUSH_BASE + 15 * _progress(move.to_square, us)
        yield Proposal(
            move,
            priority,
            f"push the passed pawn on {chess.square_name(move.from_square)} "
            f"to {name}, toward promotion",
        )
