"""Mop-up: how to turn a won ending (the opponent has only a king and pawns) into a mate.

No rule here knows how to drive a lone king to the edge, so with a queen or a rook
against a bare king the engine shuffles until the fifty-move rule. This helper scores
a move by how little room it leaves the enemy king, which is the whole idea of the
technique: take squares away, then walk our own king up to help.

* The *box* is every square the enemy king could walk to in any number of steps
  without crossing a square we attack (lines through the king are followed past it,
  since the king moving along a line does not get out of it). A smaller box is better.
* The *steps* are the squares it can move to right now.
* The *distance* is how far our king is from theirs.

A move that leaves the enemy no legal move and no check is a stalemate, a draw: it costs
STALEMATE_COST, so it is never the best move while another one exists.
"""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

#: Material lead (centipawns) at which a won ending is worth mopping up: a rook.
LEAD = 500
#: Score per square of the enemy king's box that a move takes away.
BOX_STEP = 2
#: Score per square the enemy king can no longer step to at once.
STEP_STEP = 1
#: Score per step our king walks closer to theirs.
DISTANCE_STEP = 3
#: What a stalemate costs: more than any bonus can add.
STALEMATE_COST = 1000

_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def active(view: BoardView) -> bool:
    """True when we lead by a rook or more and the opponent has only a king and pawns."""
    us = view.turn
    if view.material(us) - view.material(not us) < LEAD:
        return False
    return all(
        piece.color == us or piece.piece_type in (chess.PAWN, chess.KING)
        for piece in view.piece_map().values()
    )


def _controlled(view: BoardView, us: chess.Color, target: chess.Square) -> int:
    """Squares our pieces attack, as a bitboard, seeing through the king on `target`."""
    mask = 0
    for square, piece in view.piece_map().items():
        if piece.color != us:
            continue
        attacked = view.attacks(square).mask
        mask |= attacked
        if piece.piece_type in _SLIDERS and attacked >> target & 1:
            # The king blocks this line now, but not once it steps along it.
            df = (chess.square_file(target) > chess.square_file(square)) - (
                chess.square_file(target) < chess.square_file(square)
            )
            dr = (chess.square_rank(target) > chess.square_rank(square)) - (
                chess.square_rank(target) < chess.square_rank(square)
            )
            file, rank = chess.square_file(target) + df, chess.square_rank(target) + dr
            while 0 <= file < 8 and 0 <= rank < 8:
                beyond = chess.square(file, rank)
                mask |= 1 << beyond
                if view.piece_at(beyond):
                    break
                file, rank = file + df, rank + dr
    return mask


def _king_room(view: BoardView, us: chess.Color) -> tuple[int, int]:
    """(box, steps) of the enemy king in `view`: squares it can walk to, and squares it can step to."""
    target = view.king(not us)
    free = chess.BB_ALL & ~_controlled(view, us, target) & ~view.occupied_by(not us).mask
    region = frontier = 1 << target
    while frontier:
        reach = 0
        for square in chess.scan_forward(frontier):
            reach |= chess.BB_KING_ATTACKS[square]
        frontier = reach & free & ~region
        region |= frontier
    return chess.popcount(region), chess.popcount(chess.BB_KING_ATTACKS[target] & free)


def bonus(view: BoardView, after: BoardView) -> int:
    """Score for a move that leads to `after`: higher means less room for the enemy king."""
    us = view.turn
    if after.is_stalemate():
        return -STALEMATE_COST
    box, steps = _king_room(after, us)
    distance = chess.square_distance(after.king(us), after.king(not us))
    return BOX_STEP * (64 - box) + STEP_STEP * (8 - steps) + DISTANCE_STEP * (7 - distance)
