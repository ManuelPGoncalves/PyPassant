"""Arbiter: play the proposal that is worth most once the risk it creates is counted.

A proposal's score is its priority minus its risk. The risk of a move is the most
material the opponent can then win from one of our *other* pieces, found with the
runtime's static exchange evaluation on the position right after the move
(``view.after``). The square the move lands on is left out: the rule that proposed
the move has already priced the trade there. A winning capture that carries risk is
scored on a smaller base (see ``weight``), so it competes with saving that piece.

With no risk anywhere this is the runtime's default (the highest priority wins), so
the arbiter only changes a choice when the top proposal drops material elsewhere.
A checkmate is never penalised. Ties go to the proposal that came first.

A repeated position is a draw. When we are a pawn or more ahead, a move that repeats
an earlier position costs REPEAT_SWING. When we are a clear piece down, it earns the
same amount, since a draw then beats a loss. In between, repetition changes nothing.
The swing only breaks near-ties: a proposal with a much higher score still wins.

Piece placement breaks the ties the rules leave. Every proposal also gains a few points
(a quarter of the classic table difference, see ``knowledge/placement.py``) for moving
a piece to a better square: a knight toward the centre, a king behind its pawns until
the queens are gone and then into the centre. It is far too small to overturn a tactic.

Room to move counts too. Every proposal also gains or loses a few points for how much the
move changes the safe squares our pieces reach compared with theirs (see ``_mobility``):
a move that frees a bishop or boxes in an enemy knight is worth a little more.

A won ending is mopped up. When we lead by a rook or more and the opponent has only a
king and pawns, every proposal also scores by how little room it leaves the enemy king
and how close our king walks to it (see ``_mop_up``), and a move that stalemates costs
a thousand. Without that, a queen against a bare king shuffles until the fifty-move rule.
"""

from __future__ import annotations

import chess

from pypassant.knowledge import placement as _placement
from pypassant.modules import _fork_risk, _line_fork, _mobility, _mop_up, _threat
from pypassant.runtime.protocol import Proposal, Ranked
from pypassant.runtime.view import BoardView

#: In a won ending against a bare king, score moves by how little room they leave it.
#: False = the arbiter as before.
MOP_UP = True

#: Count queen, rook and bishop double attacks the opponent can play next move (see
#: ``_line_fork``) in the risk, next to knight and pawn forks. False = the arbiter as before.
LINE_FORK = True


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
    # A knight jump, pawn push or line-piece move that forks two of our pieces wins one of them.
    line = _line_fork.line_fork_risk(after, view.turn, move.to_square) if LINE_FORK else 0
    return max(worst, _fork_risk.fork_risk(after, view.turn), line)


CHECK_TIE_BREAK = True

#: tactics_win scores a winning capture as TACTICS_CAPTURE_BASE + the material it wins.
#: That flat base is far bigger than any piece, so a small grab beats saving a bigger piece.
TACTICS_CAPTURE_BASE = 1000
#: The base the arbiter scores such a capture with instead. Same material, smaller base,
#: so captures compete with saves on the material scale. Equal to the old base = off.
CAPTURE_BASE = 100


def weight(view: BoardView, p: Proposal, at_risk: int) -> int:
    """The proposal's priority on the material scale, for a capture that costs us.

    A winning capture from tactics_win that leaves one of our other pieces en prise
    (`at_risk` > 0) loses the flat base, so it is weighed against saving that piece.
    A clean capture keeps its base. Only a capture whose priority is exactly its base
    plus its see() gain is changed; any other proposal keeps its own priority.
    """
    if (
        at_risk
        and p.module == "tactics_win"
        and p.priority == TACTICS_CAPTURE_BASE + view.see(p.move)
    ):
        return p.priority - TACTICS_CAPTURE_BASE + CAPTURE_BASE
    return p.priority


#: Material lead (centipawns) at which a repeated position costs us: a pawn is enough.
REPEAT_LEAD = 100
#: Material deficit at which a repeated position is welcome: a clear piece down, since a
#: draw is only a relief from a lost position.
REPEAT_DEFICIT = 300
#: Score change for a move that repeats an earlier position.
REPEAT_SWING = 150


def repeat_swing(view: BoardView) -> int:
    """Score change for a move that repeats a position, from the material balance now."""
    lead = view.material(view.turn) - view.material(not view.turn)
    if lead >= REPEAT_LEAD:
        return -REPEAT_SWING
    if lead <= -REPEAT_DEFICIT:
        return REPEAT_SWING
    return 0


#: A move's change in piece placement (see knowledge/placement.py) is divided by this
#: before it joins the score, so it is a few points: enough to choose between quiet
#: moves the rules rate alike, far too little to overturn a tactic. 0 = off.
PLACEMENT_DIVISOR = 4


def placement(view: BoardView, move: chess.Move) -> int:
    """How much better the moved piece stands on its new square than on its old one."""
    if not PLACEMENT_DIVISOR:
        return 0
    us = view.turn
    piece = view.piece_type_at(move.from_square)
    # With the queens gone the king belongs in the centre, not behind its pawns.
    endgame = not view.pieces(chess.QUEEN, chess.WHITE) and not view.pieces(chess.QUEEN, chess.BLACK)
    landed = move.promotion or piece
    gain = _placement.value(landed, move.to_square, us, endgame) - _placement.value(
        piece, move.from_square, us, endgame
    )
    return int(gain / PLACEMENT_DIVISOR)


#: A move's change in room to move (see ``_mobility``: our safe squares minus theirs, weighted
#: by piece) is divided by this before it joins the score. 0 = off.
MOBILITY_DIVISOR = 2
#: The most points the mobility term can add or take away, so it never overturns a tactic.
MOBILITY_CAP = 20


def mobility(view: BoardView, move: chess.Move, before: int) -> int:
    """How much more room to move our pieces have, compared with theirs, after `move`."""
    if not MOBILITY_DIVISOR:
        return 0
    change = _mobility.balance(view.after(move), view.turn) - before
    return max(-MOBILITY_CAP, min(MOBILITY_CAP, int(change / MOBILITY_DIVISOR)))


def rank(view: BoardView, proposals: list[Proposal]) -> list[Ranked]:
    """Every proposal, best first.

    Equal scores go to a checking move first: the opponent must answer the check, so
    it cannot use that turn to win something back. Otherwise they keep the order
    they were proposed in.
    """
    swing = repeat_swing(view)
    mopping = MOP_UP and _mop_up.active(view)
    before = _mobility.balance(view, view.turn) if MOBILITY_DIVISOR else 0
    ranked = []
    for p in proposals:
        at_risk = risk(view, p.move)
        notes = [
            f"risk {at_risk}: the opponent wins {at_risk} points from another piece of ours"
            if at_risk
            else "no risk to our other pieces"
        ]
        score = weight(view, p, at_risk) - at_risk
        shift = placement(view, p.move)
        if shift:
            score += shift
            notes.append(
                f"piece placement {shift:+d}: the piece stands better there"
                if shift > 0
                else f"piece placement {shift:+d}: the piece stands worse there"
            )
        room = mobility(view, p.move, before)
        if room:
            score += room
            notes.append(
                f"room to move {room:+d}: our pieces gain space compared with theirs"
                if room > 0
                else f"room to move {room:+d}: our pieces lose space compared with theirs"
            )
        if mopping:
            extra = _mop_up.bonus(view, view.after(p.move))
            score += extra
            notes.append(
                "stalemates the opponent: a draw"
                if extra <= -_mop_up.STALEMATE_COST // 2
                else "won ending: leaves the enemy king less room"
            )
        threat = _threat.bonus(view, p.move)
        if threat:
            score += threat
            notes.append(f"new threat {threat:+d}: the move attacks something we would win")
        if swing and view.after(p.move).is_repetition(2):
            score += swing
            notes.append(
                "repeats an earlier position while ahead: a draw is not what we want"
                if swing < 0
                else "repeats an earlier position while behind: a draw is welcome"
            )
        ranked.append(Ranked(score, p, "; ".join(notes)))
    if CHECK_TIE_BREAK:
        return sorted(
            ranked, key=lambda r: (-r.score, not view.gives_check(r.proposal.move))
        )
    return sorted(ranked, key=lambda r: -r.score)


def choose(view: BoardView, proposals: list[Proposal]) -> Proposal | None:
    ranked = rank(view, proposals)
    return ranked[0].proposal if ranked else None
