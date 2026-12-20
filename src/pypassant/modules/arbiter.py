"""The arbiter: picks one move out of everything the rule modules proposed.

Score of a proposed move =
    the module's priority (how much the idea is worth positionally)
  + material it captures right away (+ promotion)
  - material the opponent can then win on any one square (static exchange)
with three overrides:
  * checkmate beats everything;
  * stalemate, insufficient material, 50-move and threefold repetition are scored
    as a draw: bad when we are ahead, good when we are behind;
  * repeating a position while ahead is discouraged.

Ties go to the higher priority, then module name, then move, so play is deterministic.
"""

from __future__ import annotations

import chess

from pypassant.knowledge.values import PIECE_VALUES
from pypassant.modules._helpers import hanging_risk, material_balance
from pypassant.runtime.protocol import Proposal, Ranked
from pypassant.runtime.view import BoardView

MATE_SCORE = 1_000_000
REPEAT_WHILE_AHEAD_PENALTY = 40
#: Share of each other module's priority that a move gets when that module proposes it too.
AGREEMENT_SHARE = 1.0
#: Modules whose proposals are candidates only, not votes (safe_fallback proposes every legal move).
SILENT_MODULES = frozenset({"safe_fallback"})


def _captured_value(view: BoardView, move: chess.Move) -> int:
    value = 0
    if view.is_en_passant(move):
        value = PIECE_VALUES[chess.PAWN]
    elif view.is_capture(move):
        captured = view.piece_type_at(move.to_square)
        value = PIECE_VALUES[captured] if captured is not None else 0
    if move.promotion:
        value += PIECE_VALUES[move.promotion] - PIECE_VALUES[chess.PAWN]
    return value


def _score(view: BoardView, p: Proposal, balance: int) -> tuple[float, str]:
    us = view.turn
    after = view.after(p.move)
    if after.is_checkmate():
        return MATE_SCORE + p.priority, "checkmate"
    is_draw = (
        after.is_stalemate()
        or after.is_insufficient_material()
        or after.halfmove_clock >= 100
        or after.is_repetition(3)
    )
    if is_draw:
        return float(-balance + p.priority), f"draws (material balance {balance:+d})"
    gained = _captured_value(view, p.move)
    risk, risk_sq = hanging_risk(after, us)
    score = p.priority + gained - risk
    note = []
    if gained:
        note.append(f"+{gained} material")
    if risk:
        note.append(f"-{risk} at {chess.square_name(risk_sq)}")
    if balance >= 100 and after.is_repetition(2):
        score -= REPEAT_WHILE_AHEAD_PENALTY
        note.append("repeats while ahead")
    return float(score), ", ".join(note)


def rank(view: BoardView, proposals: list[Proposal]) -> list[Ranked]:
    """Every proposed move once (its best proposal), best first.

    When several modules propose the same move, each one beyond the first adds
    its priority (times AGREEMENT_SHARE): two independent ideas agreeing on a
    move is evidence for it. SILENT_MODULES still propose candidates, but their
    votes do not count.
    """
    best: dict[chess.Move, Proposal] = {}
    votes: dict[chess.Move, dict[str, int]] = {}
    for p in proposals:
        cur = best.get(p.move)
        if cur is None or (p.priority, cur.module) > (cur.priority, p.module):
            best[p.move] = p
        if p.module not in SILENT_MODULES:
            seen = votes.setdefault(p.move, {})
            seen[p.module] = max(p.priority, seen.get(p.module, p.priority))
    balance = material_balance(view, view.turn)
    ranked = []
    for p in best.values():
        score, note = _score(view, p, balance)
        others = {m: v for m, v in votes.get(p.move, {}).items() if m != p.module}
        if others:
            agreement = int(AGREEMENT_SHARE * sum(others.values()))
            score += agreement
            note = ", ".join(filter(None, [note, f"agreed by {len(others)} more (+{agreement})"]))
        ranked.append(Ranked(score, p, note))
    ranked.sort(
        key=lambda r: (-r.score, -r.proposal.priority, r.proposal.module, r.proposal.move.uci())
    )
    return ranked


def choose(view: BoardView, proposals: list[Proposal]) -> Proposal | None:
    ranked = rank(view, proposals)
    return ranked[0].proposal if ranked else None
