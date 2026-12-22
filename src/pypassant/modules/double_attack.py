"""Double attacks: one quiet move that threatens two enemy pieces at once.

That covers forks, discovered attacks that reveal a second target, and checks that
also hit a piece. The rule looks one move ahead with ``view.after``: after the
candidate move, which enemy pieces could we win? ``exchange_value`` counts their
defenders, so a defended piece only counts when the capture really pays. Two or
more such threats mean the enemy can usually save only one of them.

The enemy must not be able to win anything of ours worth as much (that includes the
forking piece itself, which would kill both threats). Priority is the material we
expect to win once the enemy has saved the bigger threat (for a check, the bigger
threat, since the king must be answered first), minus one centipawn.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
}


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    them = not us
    before = _threats(view, us)
    for move in view.legal_moves:
        # Captures belong to free_material; the king does not fork.
        if view.is_capture(move) or view.piece_type_at(move.from_square) == chess.KING:
            continue
        after = view.after(move)
        if after.exchange_value(move.to_square, by=them) > 0:
            continue  # the piece that would fork can be won outright
        threats = _threats(after, us)
        if not any(square not in before for square in threats):
            continue  # the move creates no new threat
        values = sorted(threats.values(), reverse=True)
        checks = after.is_check()
        if checks:
            gain = values[0] if values else 0
        else:
            gain = values[1] if len(values) >= 2 else 0
        if gain <= 0 or _hanging_gain(after, us) >= gain:
            continue  # the enemy would win something of ours at least as big
        # One below the material itself: a sure capture of the same size wins the tie.
        yield Proposal(move, gain - 1, _reason(view, move, threats, gain, checks))


def _hanging_gain(view: BoardView, us: chess.Color) -> int:
    """The most the enemy could win by capturing one of our pieces (king excluded)."""
    best = 0
    for square in view.occupied_by(us):
        if view.piece_type_at(square) == chess.KING or not view.is_attacked_by(not us, square):
            continue
        best = max(best, view.exchange_value(square, by=not us))
    return best


def _threats(view: BoardView, us: chess.Color) -> dict[chess.Square, int]:
    """Enemy pieces, other than the king, that `us` could win, with the gain on each."""
    threats: dict[chess.Square, int] = {}
    for square in view.occupied_by(not us):
        if view.piece_type_at(square) == chess.KING or not view.is_attacked_by(us, square):
            continue
        gain = view.exchange_value(square, by=us)
        if gain > 0:
            threats[square] = gain
    return threats


def _reason(
    view: BoardView,
    move: chess.Move,
    threats: dict[chess.Square, int],
    gain: int,
    checks: bool,
) -> str:
    best = sorted(threats, key=threats.__getitem__, reverse=True)[:2]
    targets = " and ".join(
        f"the {_NAMES[view.piece_type_at(square)]} on {chess.square_name(square)}"
        for square in best
    )
    square = chess.square_name(move.to_square)
    if checks:
        return f"checks the king from {square} and attacks {targets}: about {gain} centipawns"
    return f"moves to {square} and attacks {targets} at once: about {gain} centipawns"
