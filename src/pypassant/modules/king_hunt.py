"""King hunt: in an ending without queens, walk the king toward an enemy pawn it can win.

Once the pieces are traded off, the quiet moves the other rules rate are almost all
alike, so a king wanders. A king is a fighting piece in an ending, and the plainest
plan there is to go and take the pawns nothing defends.

A target is an enemy pawn that none of their pieces defends and that our king reaches
no later than theirs does (we are to move, so a tie in distance is ours). The nearest
target wins; a king step that brings us a square closer to it is proposed. Nothing is
proposed when

* any queen is on the board (the king is not safe out in the open),
* the enemy has more than two pieces besides the king and pawns,
* an enemy pawn stands on its 6th rank or further (our king has defending to do),
* the step captures (the capture rules own those) or stalemates the enemy.

Priority 28 sits above the quiet moves of ``defense_hanging`` (at most 20, plus its
small threat bonus) and below every rule that wins or saves material, so it only
decides the move when nothing real is going on.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "endgames"

HUNT_PRIORITY = 28
#: Most pieces (not counting king and pawns) the enemy may have for the hunt to be safe.
MAX_ENEMY_PIECES = 2
#: An enemy pawn this many ranks from its own back rank is close to queening.
DANGER_PROGRESS = 5


def _progress(square: chess.Square, color: chess.Color) -> int:
    """Ranks a pawn of `color` has gained from its own back rank."""
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def _busy(view: BoardView, them: chess.Color) -> bool:
    """True when the king should stay home: queens about, many enemy pieces, or a runner."""
    for color in (chess.WHITE, chess.BLACK):
        if view.pieces(chess.QUEEN, color):
            return True
    count = sum(
        1
        for piece in view.piece_map().values()
        if piece.color == them and piece.piece_type not in (chess.PAWN, chess.KING)
    )
    if count > MAX_ENEMY_PIECES:
        return True
    return any(_progress(square, them) >= DANGER_PROGRESS for square in view.pieces(chess.PAWN, them))


def _target(view: BoardView, us: chess.Color) -> chess.Square | None:
    """The nearest enemy pawn nothing defends that our king gets to first, if any."""
    them = not us
    ours = view.king(us)
    theirs = view.king(them)
    if ours is None or theirs is None:
        return None
    best: chess.Square | None = None
    best_distance = 99
    for square in sorted(view.pieces(chess.PAWN, them)):
        if view.attackers(them, square):
            continue  # defended, so walking up to it wins nothing
        distance = chess.square_distance(ours, square)
        if distance < 2 or distance > chess.square_distance(theirs, square):
            continue  # already next to it (a capture rule's job), or their king is nearer
        if distance < best_distance:
            best, best_distance = square, distance
    return best


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    if _busy(view, not us):
        return
    target = _target(view, us)
    if target is None:
        return
    start = view.king(us)
    here = chess.square_distance(start, target)
    for move in view.legal_moves:
        if move.from_square != start or view.is_capture(move) or view.is_castling(move):
            continue
        if chess.square_distance(move.to_square, target) >= here:
            continue
        if view.after(move).is_stalemate():
            continue
        yield Proposal(
            move,
            HUNT_PRIORITY,
            f"walk the king toward the pawn on {chess.square_name(target)}, which nothing defends",
        )
