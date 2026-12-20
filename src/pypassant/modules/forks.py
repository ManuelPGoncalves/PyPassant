"""A move that attacks two valuable enemy pieces at once is a fork: they can save
only one of them, so we win the other. A check that also attacks a piece works the
same way, because the king must answer the check before anything else.

Each attacked piece counts for what we would net by capturing it (static exchange:
a defended piece is worth only the surplus). A fork's gain is the lesser of its two
threats, since the opponent saves the greater one.
"""

import chess

from pypassant.modules._helpers import piece_name
from pypassant.runtime.protocol import Proposal

LANE = "tactics"

FORK_BASE = 10
FORK_DIVISOR = 3  # a fork is worth about a third of the material it wins


def _threats(after, square, us):
    """(net gain, square) for each enemy piece, other than the king, that the piece
    now on `square` attacks and that we could win. Largest first."""
    found = []
    for target in after.attacks(square):
        piece = after.piece_at(target)
        if piece is None or piece.color == us or piece.piece_type == chess.KING:
            continue
        gain = after.exchange_value(target, by=us)
        if gain > 0:
            found.append((gain, target))
    found.sort(reverse=True)
    return found


def propose(view):
    us = view.turn
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) == chess.KING:
            continue  # a king is no fork piece
        after = view.after(move)
        threats = _threats(after, move.to_square, us)
        if after.is_check():
            if threats:
                gain, target = threats[0]
                yield Proposal(
                    move,
                    FORK_BASE + gain // FORK_DIVISOR,
                    f"{view.san(move)} checks and attacks the {piece_name(after, target)}",
                )
        elif len(threats) >= 2:
            gain = threats[1][0]
            first = threats[0][1]
            second = threats[1][1]
            yield Proposal(
                move,
                FORK_BASE + gain // FORK_DIVISOR,
                f"{view.san(move)} forks the {piece_name(after, first)} "
                f"and the {piece_name(after, second)}",
            )
