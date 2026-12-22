"""Keep material: don't leave a piece where the opponent can win it.

For each of our legal moves, look at the position just after it (the one
look-ahead a rule gets) and ask two static questions:

* how much could the opponent win on their next move by capturing one of our
  pieces? (static exchange evaluation: a defended piece only counts when the
  trade loses material for us);
* how much material does the move itself win?

Compared with standing still (where the opponent takes what is hanging now),
a move is proposed when it keeps material: it saves a piece that is attacked,
defends one, or wins material without leaving anything else to be won.
The priority is the material kept, in centipawns, so it competes with other
rules on the same scale.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "defense"


def _balance(view: BoardView, us: chess.Color) -> int:
    """Our material minus theirs, in centipawns."""
    return view.material(us) - view.material(not us)


def _most_lost(view: BoardView, us: chess.Color) -> int:
    """The most the opponent wins by capturing one of our pieces, if they move in `view`."""
    them = not us
    worst = 0
    for square in view.occupied_by(us):
        if view.is_attacked_by(them, square):
            worst = max(worst, view.exchange_value(square, by=them))
    return worst


def _reason(gain: int, hanging_now: int, hanging_after: int) -> str:
    if gain > 0:
        return (
            f"wins {gain / 100:.1f} pawns of material, and the most the opponent "
            f"can then take is {hanging_after / 100:.1f} pawns"
        )
    return (
        "stops the opponent winning material: the most they can take falls "
        f"from {hanging_now / 100:.1f} to {hanging_after / 100:.1f} pawns"
    )


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    balance = _balance(view, us)
    hanging_now = _most_lost(view, us)
    for move in view.legal_moves:
        # With nothing hanging, a quiet move (no capture, no promotion) can keep
        # no material, so skip the look-ahead for it.
        if hanging_now == 0 and not view.is_capture(move) and not move.promotion:
            continue
        after = view.after(move)
        gain = _balance(after, us) - balance
        hanging_after = _most_lost(after, us)
        # Material kept compared with standing still, where we lose `hanging_now`.
        kept = gain + hanging_now - hanging_after
        if kept <= 0:
            continue
        yield Proposal(move, kept, _reason(gain, hanging_now, hanging_after))
