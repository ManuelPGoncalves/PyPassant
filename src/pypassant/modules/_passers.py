"""Passed pawns: how much more our passed pawns are worth than theirs.

A pawn is *passed* when no enemy pawn stands in front of it on its own file or on a
neighbouring file, so only pieces can stop it.

A passer is worth more the further it has come: nothing on its 2nd rank, then 10, 20,
40, 80 and 140 points from its 3rd rank to its 7th. These are rough hand-set numbers.

``balance(view, us)`` is the worth of our passers minus theirs. It works on any view,
so a rule can compare the position now with the position after a candidate move.
"""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

#: Worth of a passed pawn by ranks gained from its own back rank (1 = its 2nd rank).
WORTH = (0, 0, 10, 20, 40, 80, 140, 0)


def _progress(square: chess.Square, color: chess.Color) -> int:
    """Ranks a pawn of `color` has gained from its own back rank."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def is_passed(view: BoardView, square: chess.Square, color: chess.Color) -> bool:
    """True if no enemy pawn stands in front of this pawn on its file or a neighbouring one."""
    file = chess.square_file(square)
    rank = chess.square_rank(square)
    for enemy in view.pieces(chess.PAWN, not color):
        if abs(chess.square_file(enemy) - file) > 1:
            continue
        enemy_rank = chess.square_rank(enemy)
        if (enemy_rank > rank) if color == chess.WHITE else (enemy_rank < rank):
            return False
    return True


def worth(view: BoardView, color: chess.Color) -> int:
    """Total worth of the passed pawns of `color`."""
    return sum(
        WORTH[_progress(square, color)]
        for square in view.pieces(chess.PAWN, color)
        if is_passed(view, square, color)
    )


def balance(view: BoardView, us: chess.Color) -> int:
    """Our passed pawns' worth minus theirs."""
    return worth(view, us) - worth(view, not us)
