"""Tactics one move deep: mate in one, and captures that win material.

* Checkmate in one: a checking move after which the opponent has no legal reply
  in check. Highest priority of all; nothing else should beat a mate.
* Winning capture: a capture whose static exchange value is positive, meaning we
  come out ahead after every recapture on that square. Ranked by how much it wins.
"""

from __future__ import annotations

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

#: Priority of a move that mates at once.
MATE_PRIORITY = 10_000

#: A winning capture scores this base plus the material it wins (SEE points).
CAPTURE_BASE = 1_000


def propose(view: BoardView):
    for move in view.legal_moves:
        # Only a checking move can mate, so skip the rest before the costlier test.
        if view.gives_check(move) and view.after(move).is_checkmate():
            yield Proposal(
                move,
                MATE_PRIORITY,
                f"checkmate: {view.san(move)} leaves the opponent in check with no legal escape",
            )

    for move in view.legal_moves:
        if not view.is_capture(move):
            continue
        gain = view.see(move)
        if gain > 0:
            yield Proposal(
                move,
                CAPTURE_BASE + gain,
                f"wins material: {view.san(move)} comes out {gain} points ahead "
                "after every recapture on that square",
            )
