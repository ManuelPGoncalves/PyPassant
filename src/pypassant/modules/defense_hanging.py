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
rules on the same scale. A keeping move that also attacks an enemy piece we
could win gets a small bonus (up to THREAT_MAX), which mostly decides between
saves of equal value: we save a piece with a counter-threat rather than by chance.

When nothing of ours is in danger, a quiet move that leaves nothing to be won
keeps all the material. Those moves are proposed too, at a low priority (1 to 20,
plus the same counter-threat bonus when they attack an enemy piece we could win),
so they only decide the move when nothing else has an idea. Among them, the move
that keeps our pieces busiest (most squares attacked in total) is preferred.
Without them, a random move often hangs a piece.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "defense"

#: Quiet moves that keep everything score 1 + activity // 4, capped at this.
QUIET_MAX = 19

#: Most a saving move can add to its priority for attacking an enemy piece.
THREAT_MAX = 20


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


def _quiet_priority(view: BoardView, us: chess.Color) -> int:
    """Low priority for a quiet, safe move: more squares attacked by our pieces ranks higher."""
    activity = sum(len(view.attacks(square)) for square in view.occupied_by(us))
    return 1 + min(activity // 4, QUIET_MAX)


def _threat(view: BoardView, us: chess.Color) -> int:
    """The most material we could win from an enemy piece on our next move (0 if none)."""
    best = 0
    for square in view.occupied_by(not us):
        if view.piece_type_at(square) == chess.KING or not view.is_attacked_by(us, square):
            continue
        best = max(best, view.exchange_value(square, by=us))
    return best


def _reason(gain: int, hanging_now: int, hanging_after: int, threat: int) -> str:
    if gain > 0:
        text = (
            f"wins {gain / 100:.1f} pawns of material, and the most the opponent "
            f"can then take is {hanging_after / 100:.1f} pawns"
        )
    else:
        text = (
            "stops the opponent winning material: the most they can take falls "
            f"from {hanging_now / 100:.1f} to {hanging_after / 100:.1f} pawns"
        )
    if threat > 0:
        text += f", and threatens {threat / 100:.1f} pawns of theirs"
    return text


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    balance = _balance(view, us)
    hanging_now = _most_lost(view, us)
    for move in view.legal_moves:
        after = view.after(move)
        gain = _balance(after, us) - balance
        hanging_after = _most_lost(after, us)
        # Material kept compared with standing still, where we lose `hanging_now`.
        kept = gain + hanging_now - hanging_after
        if kept > 0:
            threat = _threat(after, us)
            bonus = min(threat // 50, THREAT_MAX)
            yield Proposal(move, kept + bonus, _reason(gain, hanging_now, hanging_after, threat))
        elif hanging_after == 0:
            # Nothing is won or lost by this move: it is quiet, and nothing of ours
            # hangs before or after it, so it keeps all the material. A quiet move
            # that attacks an enemy piece we could win gets the same counter-threat bonus.
            threat = _threat(after, us)
            bonus = min(threat // 50, THREAT_MAX)
            text = "keeps every piece safe: nothing of ours can be won after this move"
            if threat > 0:
                text += f", and threatens {threat / 100:.1f} pawns of theirs"
            yield Proposal(move, _quiet_priority(after, us) + bonus, text)
