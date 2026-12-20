"""A move that makes an enemy piece winnable which we could not win before the move
is a threat: the opponent must move or defend that piece at once. This covers a
single new attacker, a capture that removes the only defender of a piece, and a
move that unmasks a slider onto a loose piece.

Only new threats count, and a fork or a pin on the same piece is left to its own
rule. The priority is low because a single threat is easy to answer.
"""

import chess

from pypassant.modules._helpers import piece_name
from pypassant.runtime.protocol import Proposal

LANE = "tactics"

THREAT_BASE = 2
THREAT_DIVISOR = 16  # a single threat is worth about a sixteenth of the material it wins


def propose(view):
    us = view.turn
    already = {
        square
        for square, piece in view.piece_map().items()
        if piece.color != us
        and piece.piece_type != chess.KING
        and view.exchange_value(square, by=us) > 0
    }
    for move in view.legal_moves:
        after = view.after(move)
        best = None
        for square, piece in after.piece_map().items():
            if piece.color == us or piece.piece_type == chess.KING or square in already:
                continue
            if not after.attackers(us, square):
                continue
            gain = after.exchange_value(square, by=us)
            if gain > 0 and (best is None or gain > best[0]):
                best = (gain, square)
        if best is not None:
            gain, square = best
            yield Proposal(
                move,
                THREAT_BASE + gain // THREAT_DIVISOR,
                f"{view.san(move)} makes the {piece_name(after, square)} a target we can win",
            )
