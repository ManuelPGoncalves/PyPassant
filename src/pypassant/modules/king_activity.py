"""Endgames: walk our king toward the passed pawns. Behind our own passed pawn it
supports the push; in front of theirs it blockades. With no passed pawn and no
queen on the board, it heads for the center instead."""

import chess

from pypassant.knowledge.values import CENTER
from pypassant.modules._helpers import is_endgame, is_passed_pawn
from pypassant.runtime.protocol import Proposal

LANE = "endgames"

# Below passed-pawn pushes (8 and up), above the idle fallback (0 to 3).
PAWN_PRIORITY = 6
CENTER_PRIORITY = 4


def _pawn_targets(view, us):
    """For each passed pawn: the square on our side of it (behind ours, in front
    of theirs), where our king does the most good."""
    step = 1 if us == chess.WHITE else -1
    targets = []
    for color in (us, not us):
        for square in view.pieces(chess.PAWN, color):
            if not is_passed_pawn(view, square, color):
                continue
            rank = chess.square_rank(square) - step
            if 0 <= rank <= 7:
                targets.append(chess.square(chess.square_file(square), rank))
    return targets


def propose(view):
    if not is_endgame(view):
        return
    us = view.turn
    king = view.king(us)
    if king is None:
        return
    targets = _pawn_targets(view, us)
    priority, goal = PAWN_PRIORITY, "the passed pawns"
    if not targets:
        queens = len(view.pieces(chess.QUEEN, chess.WHITE))
        queens += len(view.pieces(chess.QUEEN, chess.BLACK))
        if queens:
            return  # a king walk with queens on the board only invites checks
        targets = list(CENTER)
        priority, goal = CENTER_PRIORITY, "the center"

    def distance(square):
        return min(chess.square_distance(square, t) for t in targets)

    now = distance(king)
    for move in view.legal_moves:
        if move.from_square != king or distance(move.to_square) >= now:
            continue
        yield Proposal(move, priority, f"{view.san(move)} brings the king toward {goal}")
