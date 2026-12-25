"""How much the opponent wins next move with a queen, rook or bishop double attack.

``_fork_risk`` sees knight jumps and pawn pushes that fork two of our pieces. The
opponent's ``double_attack`` rule plays the same trick with the line pieces too: a queen
check that also hits a loose knight, a bishop that lands between two undefended pieces.
This counts those. The line piece moves to an empty square it reaches now, and from there
it attacks along its lines (blocked by whatever stands in the way, as on the board).

``line_fork_risk(after, us)`` takes the position right after our candidate move and
returns the most they can win that way, in centipawns. It is a static count, not a search.
"""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

VALUES = {chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900}
PAWN = 100
#: A forker we could capture is only safe on its square if it is defended and the cheapest
#: piece that attacks it is worth at least this much more than the forker.
KEEP_MARGIN = 100


def _reach(square: int, piece_type: int, occupied: int) -> int:
    """The squares a line piece of `piece_type` on `square` attacks, as a bitboard."""
    hits = 0
    if piece_type in (chess.BISHOP, chess.QUEEN):
        hits |= chess.BB_DIAG_ATTACKS[square][chess.BB_DIAG_MASKS[square] & occupied]
    if piece_type in (chess.ROOK, chess.QUEEN):
        hits |= chess.BB_RANK_ATTACKS[square][chess.BB_RANK_MASKS[square] & occupied]
        hits |= chess.BB_FILE_ATTACKS[square][chess.BB_FILE_MASKS[square] & occupied]
    return hits


def _can_keep(after: BoardView, us: chess.Color, landing: int, origin: int, forker: int) -> bool:
    """True if the forking piece survives on `landing` (we cannot just take it)."""
    ours = after.attackers(us, landing)
    if not ours:
        return True
    worth = {**VALUES, chess.PAWN: PAWN}  # a king that can capture is worth "everything"
    cheapest = min(worth.get(after.piece_type_at(s), 10_000) for s in ours)
    defenders = [s for s in after.attackers(not us, landing) if s != origin]
    return bool(defenders) and cheapest >= forker + KEEP_MARGIN


def _gain(after: BoardView, us: chess.Color, landing: int, origin: int, forker: int, targets: int) -> int:
    """What the line piece wins from `landing`, or 0 if it forks nothing it can keep."""
    losses = []
    check = False
    for target in chess.SquareSet(targets):
        kind = after.piece_type_at(target)
        if kind == chess.KING:
            check = True
        else:
            # A defended target is a trade for them: they only gain the difference.
            defended = bool(after.attackers(us, target))
            losses.append(max(0, VALUES[kind] - forker) if defended else VALUES[kind])
    losses.sort(reverse=True)
    if check:
        gain = losses[0] if losses else 0  # we must answer the check, so they take the best
    else:
        gain = losses[1] if len(losses) > 1 else 0  # we save the best, they take the next
    if gain and _can_keep(after, us, landing, origin, forker):
        return gain
    return 0


def line_fork_risk(after: BoardView, us: chess.Color, moved_to: int) -> int:
    """Most material the opponent wins with one queen, rook or bishop move that hits two
    of our pieces (or our king and one piece).

    The piece that just moved to `moved_to` is left out when they can already take it
    there: the rule that proposed the move priced that trade, and they cannot both take
    it and fork with the same move.
    """
    if after.is_check():
        return 0  # they must answer our check first
    them = not us
    occupied = after.occupied_by(chess.WHITE).mask | after.occupied_by(chess.BLACK).mask
    valuable = 0
    for kind in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING):
        valuable |= after.pieces(kind, us).mask
    if after.is_attacked_by(them, moved_to):
        valuable &= ~chess.BB_SQUARES[moved_to]
    worst = 0
    for kind in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        for origin in after.pieces(kind, them):
            if after.is_pinned(them, origin):
                continue
            moved = occupied & ~chess.BB_SQUARES[origin]
            for landing in chess.SquareSet(after.attacks(origin).mask & ~occupied):
                targets = _reach(landing, kind, moved) & valuable
                if chess.popcount(targets) >= 2:
                    worst = max(worst, _gain(after, us, landing, origin, VALUES[kind], targets))
    return worst
