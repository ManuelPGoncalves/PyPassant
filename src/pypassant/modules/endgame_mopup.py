"""When the opponent has only a bare king (or king and pawns) and we have a
rook or more: drive their king to the edge, bring ours close, take its squares."""

import chess

from pypassant.modules._helpers import center_distance, non_pawn_material
from pypassant.runtime.protocol import Proposal

LANE = "endgames"


def _king_freedom(after, king_sq, attacker):
    """Squares next to the defending king it could step to."""
    free = 0
    for sq in chess.SquareSet(chess.BB_KING_ATTACKS[king_sq]):
        occupant = after.color_at(sq)
        if occupant == (not attacker):
            continue  # blocked by its own piece
        if not after.is_attacked_by(attacker, sq):
            free += 1
    return free


def propose(view):
    us, them = view.turn, not view.turn
    if non_pawn_material(view, them) > 0 or non_pawn_material(view, us) < 500:
        return
    for move in view.legal_moves:
        after = view.after(move)
        if after.is_stalemate():
            continue
        their_king, our_king = after.king(them), after.king(us)
        score = (
            8 * center_distance(their_king)
            + 4 * (14 - chess.square_manhattan_distance(our_king, their_king))
            + 6 * (8 - _king_freedom(after, their_king, us))
        )
        yield Proposal(move, score // 2, f"{view.san(move)} herds the king to the edge")
