"""A piece pinned to a king or to a more valuable piece cannot step away without
losing what stands behind it. If one of our moves attacks such a piece and it
was not winnable before the move, the opponent must defend it at once.

Only new threats count: a piece we could already win before the move is left
to win_material and forks. The priority is lower than a fork's, because a single
pinned piece can still be defended with one move.
"""

import chess

from pypassant.knowledge.values import PIECE_VALUES
from pypassant.modules._helpers import piece_name
from pypassant.runtime.protocol import Proposal

LANE = "tactics"

PIN_BASE = 6
PIN_DIVISOR = 8  # a pin threat is worth about an eighth of the material it wins

SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def _sign(x: int) -> int:
    return (x > 0) - (x < 0)


def _pinned_to(after, square, us):
    """The square of the enemy piece behind `square` on the line of one of our sliders,
    when that piece is the king or worth more than the piece on `square`. None if the
    piece on `square` is not pinned that way."""
    target = after.piece_type_at(square)
    for attacker in after.attackers(us, square):
        if after.piece_type_at(attacker) not in SLIDERS:
            continue
        df = _sign(chess.square_file(square) - chess.square_file(attacker))
        dr = _sign(chess.square_rank(square) - chess.square_rank(attacker))
        f, r = chess.square_file(square) + df, chess.square_rank(square) + dr
        while 0 <= f < 8 and 0 <= r < 8:
            beyond = chess.square(f, r)
            piece = after.piece_at(beyond)
            if piece is not None:
                if piece.color != us and (
                    piece.piece_type == chess.KING
                    or PIECE_VALUES[piece.piece_type] > PIECE_VALUES[target]
                ):
                    return beyond
                break
            f, r = f + df, r + dr
    return None


def propose(view):
    us = view.turn
    for move in view.legal_moves:
        after = view.after(move)
        best = None
        for square, piece in after.piece_map().items():
            if piece.color == us or piece.piece_type == chess.KING:
                continue
            if not after.attackers(us, square):
                continue
            behind = _pinned_to(after, square, us)
            if behind is None:
                continue
            gain = after.exchange_value(square, by=us)
            if gain <= 0 or view.exchange_value(square, by=us) > 0:
                continue  # not winnable, or already winnable before the move
            if best is None or gain > best[0]:
                best = (gain, square, behind)
        if best is not None:
            gain, square, behind = best
            yield Proposal(
                move,
                PIN_BASE + gain // PIN_DIVISOR,
                f"{view.san(move)} attacks the {piece_name(after, square)} "
                f"pinned to the {piece_name(after, behind)}",
            )
