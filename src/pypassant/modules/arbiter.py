"""Arbiter: play the proposal that is worth most once the risk it creates is counted.

A proposal's score is its priority minus its risk. The risk of a move is the most
material the opponent can then win from one of our *other* pieces, found with the
runtime's static exchange evaluation on the position right after the move
(``view.after``). The square the move lands on is left out: the rule that proposed
the move has already priced the trade there.

With no risk anywhere this is the runtime's default (the highest priority wins), so
the arbiter only changes a choice when the top proposal drops material elsewhere.
A checkmate is never penalised. Ties go to the proposal that came first.
"""

from __future__ import annotations

import chess

from pypassant.runtime.protocol import Proposal, Ranked
from pypassant.runtime.view import BoardView


def risk(view: BoardView, move: chess.Move) -> int:
    """Most material the opponent wins from one of our other pieces after `move`."""
    after = view.after(move)
    if after.is_checkmate():
        return 0
    them = not view.turn
    worst = 0
    for square, piece in after.piece_map().items():
        if piece.color != view.turn or square == move.to_square:
            continue
        if after.is_attacked_by(them, square):
            worst = max(worst, after.exchange_value(square, by=them))
    return worst


CHECK_TIE_BREAK = True


def rank(view: BoardView, proposals: list[Proposal]) -> list[Ranked]:
    """Every proposal, best first.

    Equal scores go to a checking move first: the opponent must answer the check, so
    it cannot use that turn to win something back. Otherwise they keep the order
    they were proposed in.
    """
    ranked = []
    for p in proposals:
        at_risk = risk(view, p.move)
        note = (
            f"risk {at_risk}: the opponent wins {at_risk} points from another piece of ours"
            if at_risk
            else "no risk to our other pieces"
        )
        ranked.append(Ranked(p.priority - at_risk, p, note))
    if CHECK_TIE_BREAK:
        return sorted(
            ranked, key=lambda r: (-r.score, not view.gives_check(r.proposal.move))
        )
    return sorted(ranked, key=lambda r: -r.score)


def choose(view: BoardView, proposals: list[Proposal]) -> Proposal | None:
    ranked = rank(view, proposals)
    return ranked[0].proposal if ranked else None
