"""If a capture wins material after all the trades on that square, take it.
If we are ahead, even trades are welcome: simplifying makes the win easier."""

from pypassant.modules._helpers import material_balance, piece_name
from pypassant.runtime.protocol import Proposal

LANE = "tactics"

AHEAD = 300


def propose(view):
    ahead = material_balance(view, view.turn) >= AHEAD
    for move in view.legal_moves:
        if not view.is_capture(move):
            continue
        gain = view.see(move)
        if gain > 0:
            target = "pawn" if view.is_en_passant(move) else piece_name(view, move.to_square)
            yield Proposal(move, 20, f"{view.san(move)} wins the {target} (+{gain})")
        elif gain == 0 and ahead:
            yield Proposal(move, 15, f"{view.san(move)} trades pieces while ahead")
