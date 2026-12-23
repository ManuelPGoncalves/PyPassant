"""Opening development: castle, take the centre with pawns, get the minor pieces out.

Quiet moves only (captures belong to the tactical rules). A developing move is
proposed only if it does not lose material on its square, checked with the static
exchange evaluation. Priorities run from 25 to 50, so a tactical rule with a
higher priority still wins, and these still beat the random fallback.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "positional"

#: Development is urged only in the opening; after that the position decides.
LAST_OPENING_MOVE = 12

CASTLE = 50
KNIGHT_TO_POST = 40  # a knight out to c3, f3, c6 or f6
CENTRE_PAWN = 35  # a double step to d4, e4, d5 or e5
BISHOP_OUT = 30  # a bishop off its back rank
KNIGHT_OUT = 25  # any other knight off its back rank

#: Squares a knight leaves its back rank for (c3, f3 for White; c6, f6 for Black).
KNIGHT_POSTS = {chess.C3, chess.F3, chess.C6, chess.F6}
#: The four central squares a pawn double-step can reach from the second/seventh rank.
CENTRAL_PAWN_TARGETS = {chess.D4, chess.E4, chess.D5, chess.E5}

#: Rank index of each side's back rank (minor pieces) and pawn rank (starting squares).
BACK_RANK = {chess.WHITE: 0, chess.BLACK: 7}
PAWN_RANK = {chess.WHITE: 1, chess.BLACK: 6}


def propose(view: BoardView) -> Iterator[Proposal]:
    for move in view.legal_moves:
        if view.is_castling(move):
            yield Proposal(move, CASTLE, "castle the king to safety and connect the rooks")
        elif view.fullmove_number <= LAST_OPENING_MOVE and not view.is_capture(move):
            found = _development(view, move)
            # Only a developing move that does not hang material is worth proposing.
            if found is not None and view.see(move) >= 0:
                yield Proposal(move, *found)


def _development(view: BoardView, move: chess.Move) -> tuple[int, str] | None:
    """Priority and reason if `move` develops a pawn or minor piece, else None."""
    rank = chess.square_rank(move.from_square)
    piece = view.piece_type_at(move.from_square)
    if piece == chess.PAWN:
        if rank == PAWN_RANK[view.turn] and move.to_square in CENTRAL_PAWN_TARGETS:
            return CENTRE_PAWN, "push a pawn two squares to claim the centre"
        return None
    if rank != BACK_RANK[view.turn]:
        return None  # only pieces still on their back rank are developed here
    if piece == chess.KNIGHT:
        if move.to_square in KNIGHT_POSTS:
            return KNIGHT_TO_POST, "develop the knight to a central post"
        if chess.square_file(move.to_square) in (0, 7):
            return None  # a knight on the a- or h-file is badly placed
        return KNIGHT_OUT, "bring a knight off the back rank"
    if piece == chess.BISHOP:
        return BISHOP_OUT, "bring a bishop out onto an open diagonal"
    return None
