"""Pawn tempo: a quiet pawn push that attacks an enemy piece we could win.

A single threat is not a fork, so ``double_attack`` ignores it, and ``defense_hanging``
only answers threats against our own pieces. A pawn is the cheapest attacker there is:
the push costs nothing if the pawn is safe, and the enemy must move or defend the
piece. That is a tempo, and this rule proposes such a push when:

* it is a one-square or two-square push (no capture, no promotion);
* after the push the pawn attacks a knight, bishop, rook or queen of the enemy that
  we would win (``exchange_value`` > 0, so defended pieces count only when the
  trade pays);
* ``view.see(move) >= 0``, so the pawn is not lost on its square;
* the enemy could not then win anything of ours at least as big as that threat;
* the push does not stalemate the enemy.

Priority is 20 plus one per 100 centipawns of the threat, capped at 24. That sits
above the quiet moves of ``defense_hanging`` (at most 20) and below the bigger
rules, so it only decides the move when no real idea is on the board.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "positional"

TEMPO_BASE = 20
TEMPO_CAP = 24

_TARGETS = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
_NAMES = {
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
}


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) != chess.PAWN or view.is_capture(move):
            continue
        if move.promotion or chess.square_file(move.from_square) != chess.square_file(move.to_square):
            continue  # promotions and pawn captures belong to other rules
        after = view.after(move)
        target, gain = _tempo_target(after, move.to_square, us)
        if target is None or view.see(move) < 0 or after.is_stalemate():
            continue
        if _hanging_gain(after, us) >= gain:
            continue  # the enemy would win something of ours at least as big
        priority = min(TEMPO_CAP, TEMPO_BASE + gain // 100)
        reason = (
            f"push the pawn to {chess.square_name(move.to_square)}, attacking the "
            f"{_NAMES[after.piece_type_at(target)]} on {chess.square_name(target)}"
        )
        yield Proposal(move, priority, reason)


def _tempo_target(view: BoardView, pawn: chess.Square, us: chess.Color) -> tuple[chess.Square | None, int]:
    """The enemy piece the pawn on `pawn` attacks that we would win most from, and the gain."""
    best: chess.Square | None = None
    best_gain = 0
    for square in view.attacks(pawn):
        if view.color_at(square) != (not us) or view.piece_type_at(square) not in _TARGETS:
            continue
        gain = view.exchange_value(square, by=us)
        if gain > best_gain:
            best, best_gain = square, gain
    return best, best_gain


def _hanging_gain(view: BoardView, us: chess.Color) -> int:
    """The most the enemy could win by capturing one of our pieces (king excluded)."""
    best = 0
    for square in view.occupied_by(us):
        if view.piece_type_at(square) == chess.KING or not view.is_attacked_by(not us, square):
            continue
        best = max(best, view.exchange_value(square, by=not us))
    return best
