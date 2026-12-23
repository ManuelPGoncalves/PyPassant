"""Rook on the seventh: a quiet rook move onto the enemy's second-last rank.

From the seventh rank (the second for Black) a rook attacks the enemy pawns that
have not moved yet, and it can cut the enemy king off from its back rank. The
``activity`` rule only moves a rook to a more open file, so a rook that reaches
the seventh rank on a file that is no more open is left to chance; this rule
proposes it.

Quiet moves only (captures belong to the tactical rules), and the static exchange
check ``view.see(move) >= 0`` keeps the rook off a square where it is simply lost.
The rook must attack an enemy pawn on that rank or cut off the enemy king on its
back rank, otherwise the move has no purpose. Priority 35 sits above the rook's
semi-open-file bonus and the minor pieces' mobility, and below material gains.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "positional"

ROOK_ON_SEVENTH = 35

#: Index of the enemy's second-last rank, keyed by our colour: the 7th rank for White, the 2nd for Black.
_SEVENTH = {chess.WHITE: 6, chess.BLACK: 1}
#: Index of the enemy's back rank, keyed by our colour: the 8th rank for White, the 1st for Black.
_BACK = {chess.WHITE: 7, chess.BLACK: 0}
_WORD = {chess.WHITE: "seventh", chess.BLACK: "second"}


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    them = not us
    seventh = _SEVENTH[us]
    for move in view.legal_moves:
        if view.is_capture(move) or move.promotion or view.is_castling(move):
            continue  # captures, promotions and castling belong to other rules
        if view.piece_type_at(move.from_square) != chess.ROOK:
            continue
        if chess.square_rank(move.to_square) != seventh:
            continue
        if chess.square_rank(move.from_square) == seventh:
            continue  # sliding along the rank it already holds is not an invasion
        if view.see(move) < 0:
            continue
        after = view.after(move)
        if after.is_stalemate():
            continue
        pawns = sorted(
            square
            for square in after.attacks(move.to_square)
            if chess.square_rank(square) == seventh
            and after.piece_type_at(square) == chess.PAWN
            and after.color_at(square) == them
        )
        king = after.king(them)
        cut_off = king is not None and chess.square_rank(king) == _BACK[us]
        if pawns:
            targets = ", ".join(chess.square_name(square) for square in pawns)
            reason = f"put the rook on the {_WORD[us]} rank, attacking the enemy pawns on {targets}"
        elif cut_off:
            reason = f"put the rook on the {_WORD[us]} rank, cutting the enemy king off from its back rank"
        else:
            continue
        yield Proposal(move, ROOK_ON_SEVENTH, reason)
