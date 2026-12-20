"""Stop a pawn that would promote on the next move.

The arbiter scores a move by what it captures and what it loses on one square.
A promotion is not a capture, so it is invisible to it: a pawn one step from the
last rank costs us a queen if we ignore it, and no score shows that. This rule
checks each of our moves with static patterns on the position after it: can an
opponent pawn one step from promotion move onto the last rank, onto a square we
do not attack?

Moves that leave such a pawn free get no bonus. If at least one move stops it,
the moves that stop it get a large bonus, so the arbiter chooses among them.
If every move leaves the pawn free, or none does, this rule says nothing.
"""

import chess

from pypassant.modules._helpers import relative_rank
from pypassant.runtime.protocol import Proposal

LANE = "defense"

#: Bonus for every move that stops the pawn. Bigger than the gain from most
#: captures, smaller than the mate guard's bonus.
STOP_BONUS = 1500

#: Relative rank of a pawn one step from promotion (0 = its own back rank, 7 = last rank).
ONE_STEP_FROM_PROMOTION = 6


def _promotion_free(after, them):
    """True if, in `after` (opponent to move), one of their pawns can promote on
    the next move onto a square we do not attack. A check must be answered first,
    so it is not counted (as in the mate guard)."""
    if after.is_check():
        return False
    us = not them
    ours = int(after.occupied_by(us))
    for square in after.pieces(chess.PAWN, them):
        if relative_rank(square, them) != ONE_STEP_FROM_PROMOTION:
            continue
        forward = square + 8 if them == chess.WHITE else square - 8
        targets = chess.BB_PAWN_ATTACKS[them][square] & ours
        if after.piece_at(forward) is None:
            targets |= chess.BB_SQUARES[forward]
        for dest in chess.SquareSet(targets):
            if not after.is_attacked_by(us, dest):
                return True
    return False


def propose(view):
    them = not view.turn
    safe, unsafe = [], 0
    for move in view.legal_moves:
        if _promotion_free(view.after(move), them):
            unsafe += 1
        else:
            safe.append(move)
    if unsafe == 0 or not safe:
        return
    for move in safe:
        yield Proposal(move, STOP_BONUS, f"{view.san(move)} stops a pawn from promoting")
