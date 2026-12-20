"""If a move checkmates, play it."""

from pypassant.runtime.protocol import Proposal

LANE = "tactics"


def propose(view):
    for move in view.legal_moves:
        if view.gives_check(move) and view.after(move).is_checkmate():
            yield Proposal(move, 1000, f"{view.san(move)} is checkmate")
