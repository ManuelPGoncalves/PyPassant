"""Trapped pieces: a quiet move that attacks an enemy piece with nowhere safe to go.

A single threat is usually parried by moving the threatened piece, which is what
defense_hanging proposes on the other side. A piece that has no safe square to flee
to cannot be saved that way, so the threat wins it. This rule proposes a quiet move
after which such a piece (not a pawn or king) is undefended and we can win it, it
was not already trapped before the move, and the opponent cannot win anything of
ours at least as big.

Everything is one move ahead: ``view.after`` gives the position after our move, and
the flight test below is static on that position. A square counts as safe for the
piece when we do not attack it, or when our cheapest attacker is worth at least as
much as the piece (the trade there is no gain for us). Pinned pieces cannot flee.

The priority is half the material won: a trap can still be met by a defender that
the static test does not see, so it ranks below a sure capture.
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

#: Values for the flight test. A king is never a cheap attacker, so it counts as very dear.
_VALUE = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 10_000,
}


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    them = not us
    before = _trapped(view, us)
    for move in view.legal_moves:
        # Captures are tactics_win's business, and the king does not trap anything.
        if view.is_capture(move) or view.piece_type_at(move.from_square) == chess.KING:
            continue
        after = view.after(move)
        new = {
            square: gain
            for square, gain in _trapped(after, us).items()
            if square not in before
        }
        if not new:
            continue
        if after.exchange_value(move.to_square, by=them) > 0:
            continue  # the piece we moved can be won outright, so the trap is not the point
        gain = max(new.values())
        if _hanging_gain(after, us) >= gain:
            continue  # the opponent would win something of ours at least as big
        target = max(new, key=new.__getitem__)
        yield Proposal(move, gain // 2, _reason(after, target, gain))


def _trapped(view: BoardView, us: chess.Color) -> dict[chess.Square, int]:
    """Enemy pieces we can win that have no safe square to flee to, with the gain on each."""
    trapped: dict[chess.Square, int] = {}
    for square in view.occupied_by(not us):
        piece = view.piece_type_at(square)
        if piece in (chess.KING, chess.PAWN) or not view.is_attacked_by(us, square):
            continue
        if _can_flee(view, us, square, piece):
            continue  # cheap test first: most attacked pieces can move away
        gain = view.exchange_value(square, by=us)
        if gain >= _VALUE[piece]:  # undefended: a defender would have to be found, too
            trapped[square] = gain
    return trapped


def _can_flee(view: BoardView, us: chess.Color, square: chess.Square, piece: chess.PieceType) -> bool:
    """True if the enemy piece on `square` has a move to a square that is not lost."""
    them = not us
    if view.is_pinned(them, square):
        return False
    if piece == chess.PAWN:
        step = square + 8 if them == chess.WHITE else square - 8
        targets = [step] if 0 <= step < 64 and view.piece_at(step) is None else []
    else:
        targets = [sq for sq in view.attacks(square) if view.piece_at(sq) is None]
    for target in targets:
        if not view.is_attacked_by(us, target):
            return True
        if view.is_attacked_by(them, target) and _cheapest_attacker(view, us, target) >= _VALUE[piece]:
            return True
    return False


def _cheapest_attacker(view: BoardView, us: chess.Color, square: chess.Square) -> int:
    """Value of our least valuable piece that attacks `square`."""
    return min(_VALUE[view.piece_type_at(sq)] for sq in view.attackers(us, square))


def _hanging_gain(view: BoardView, us: chess.Color) -> int:
    """The most the enemy could win by capturing one of our pieces (king excluded)."""
    best = 0
    for square in view.occupied_by(us):
        if view.piece_type_at(square) == chess.KING or not view.is_attacked_by(not us, square):
            continue
        best = max(best, view.exchange_value(square, by=not us))
    return best


def _reason(view: BoardView, target: chess.Square, gain: int) -> str:
    name = _NAMES[view.piece_type_at(target)]
    return (
        f"attacks the {name} on {chess.square_name(target)}, which has no safe square "
        f"to move to, so it cannot be saved by moving: about {gain} centipawns"
    )
