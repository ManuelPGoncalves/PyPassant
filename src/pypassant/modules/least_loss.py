"""Least loss: when no other rule has an idea, don't play a random move.

Some positions leave every rule silent: no capture wins anything, no move keeps
material (defense_hanging proposes nothing when every move leaves a piece en
prise), and no quiet move is safe. The runtime then plays a random legal move,
which often hangs a piece for nothing.

It acts only where defense_hanging has nothing to propose, that is, where every
legal move leaves something en prise. For each of our legal moves it then scores the
material balance after the position it leads to, once the opponent has taken the
most it can (static exchange evaluation, the same look-ahead defense_hanging uses).
Only the best-scoring moves are proposed, with a small tie-break for counter-threats
and activity.

The priority is far below zero, so every other rule's proposal (and every move
the arbiter would pick over them) beats these. The arbiter plays one of them only
when nothing else was proposed.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "defense"

#: Offset that puts every proposal far below the priorities of the other rules.
FALLBACK_BASE = 10_000

#: Most the counter-threat tie-break can add to a proposal's priority.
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


def _threat(view: BoardView, us: chess.Color) -> int:
    """The most material we could win from an enemy piece on our next move (0 if none)."""
    best = 0
    for square in view.occupied_by(not us):
        if view.piece_type_at(square) == chess.KING or not view.is_attacked_by(us, square):
            continue
        best = max(best, view.exchange_value(square, by=us))
    return best


def _activity(view: BoardView, us: chess.Color) -> int:
    """Squares attacked by our pieces in total."""
    return sum(len(view.attacks(square)) for square in view.occupied_by(us))


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    balance = _balance(view, us)
    hanging_now = _most_lost(view, us)
    # Net material after the opponent's best capture, relative to now.
    scored = []
    for move in view.legal_moves:
        after = view.after(move)
        gain = _balance(after, us) - balance
        hanging_after = _most_lost(after, us)
        if hanging_after == 0 or gain + hanging_now - hanging_after > 0:
            # defense_hanging has a move to propose here, so this rule stays quiet.
            return
        scored.append((gain - hanging_after, move, after))
    if not scored:
        return
    best = max(net for net, _, _ in scored)
    for net, move, after in scored:
        if net != best:
            continue
        bonus = min(_threat(after, us) // 50, THREAT_MAX) + min(_activity(after, us) // 8, 10)
        yield Proposal(
            move,
            net + bonus - FALLBACK_BASE,
            f"no rule had a better idea: after this move the material balance is "
            f"{net / 100:+.1f} pawns once the opponent has taken the most it can",
        )
