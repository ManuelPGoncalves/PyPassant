"""Don't hand the opponent a checkmate in one.

Our rules see the position after our move, but not the opponent's replies, so
defense_mate (which only looks at the position we are in) cannot tell that a move
allows a mate. This module runs the same static mate-in-one check on the position
after each of our legal moves. When at least one of our moves allows a mate in one
and others do not, the moves that allow none are proposed at SAFE_PRIORITY plus the
material they win (minus what they leave hanging), so the mating reply is not played.
When every move allows the mate, or none does, nothing is proposed here.

Skipped on purpose: a position where the opponent already threatens mate (that is
defense_mate's job), and our own checks (the opponent must answer the check, which
the static test does not model). Mates for us are never blocked.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.modules import _common
from pypassant.modules.defense_mate import _mate_threat
from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "defense"

#: Priority of a move that allows no mate in one, before the material it wins or loses.
SAFE_PRIORITY = 2900

#: Largest tie-break from how many squares our pieces attack afterwards.
ACTIVITY_MAX = 19


def _allows_mate(after: BoardView, them: chess.Color) -> bool:
    """True if, after our move, the opponent has a checking move that mates us.

    A move that gives check is not judged (the opponent must answer it, and the
    static test does not model that). A move that already mates is never a threat.
    """
    if after.is_check() or after.is_checkmate():
        return False
    return _mate_threat(after, them)


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    them = not us
    if _mate_threat(view, them):
        return  # the opponent already threatens mate: defense_mate decides
    options = []
    for move in view.legal_moves:
        after = view.after(move)
        options.append((move, after, _allows_mate(after, them)))
    if not any(allows for _, _, allows in options):
        return  # no move of ours allows a mate in one: nothing to guard
    balance = _common.balance(view, us)
    for move, after, allows in options:
        if allows:
            continue
        gain = _common.balance(after, us) - balance
        left = _common.most_lost(after, us)
        busy = min(_common.activity(after, us) // 4, ACTIVITY_MAX)  # a small tie-break
        priority = SAFE_PRIORITY + gain - left + busy
        yield Proposal(
            move,
            priority,
            "avoids a checkmate in one: after some of our moves the opponent mates next move, "
            "but after this one they have no mating reply",
        )
