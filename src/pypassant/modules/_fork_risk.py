"""How much the opponent wins next move by forking two of our pieces.

A fork is a knight jump or a pawn push that lands on a square from which it attacks two
of our pieces at once (or our king and one piece). We can save only one, so they win
the other. Nothing else in the rulebook sees this: the capture risk only counts pieces
that are already attacked. The opponent's own rules do play such forks (``double_attack``).

``fork_risk(after, us)`` takes the position right after our candidate move and returns
the most they can win that way, in centipawns. It is a static count, not a search.
"""

from __future__ import annotations

import chess

from pypassant.runtime.view import BoardView

VALUES = {chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900}
PAWN = 100
#: A forker we could capture is only safe on its square if it is defended and the cheapest
#: piece that attacks it is worth at least this much more than the forker.
KEEP_MARGIN = 100


def _can_keep(after: BoardView, us: chess.Color, landing: int, forker_square: int, forker: int) -> bool:
    """True if the forking piece survives on `landing` (we cannot just take it)."""
    ours = after.attackers(us, landing)
    if not ours:
        return True
    worth = {**VALUES, chess.PAWN: PAWN}  # a king that can capture is worth "everything"
    cheapest = min(worth.get(after.piece_type_at(s), 10_000) for s in ours)
    defenders = [s for s in after.attackers(not us, landing) if s != forker_square]
    return bool(defenders) and cheapest >= forker + KEEP_MARGIN


def _fork_gain(
    after: BoardView, us: chess.Color, landing: int, forker_square: int, forker: int, hits: int
) -> int:
    """What the forker wins from `landing`, or 0 if it can't keep the square or forks nothing."""
    losses = []
    check = False
    for target in chess.SquareSet(hits & after.occupied_by(us).mask):
        kind = after.piece_type_at(target)
        if kind == chess.KING:
            check = True
        elif kind in VALUES:
            # A defended target is a trade for them: they only gain the difference.
            defended = bool(after.attackers(us, target))
            losses.append(max(0, VALUES[kind] - forker) if defended else VALUES[kind])
    losses.sort(reverse=True)
    if check:
        gain = losses[0] if losses else 0  # we must answer the check, so they take the best
    else:
        gain = losses[1] if len(losses) > 1 else 0  # we save the best, they take the next
    if gain and _can_keep(after, us, landing, forker_square, forker):
        return gain
    return 0


def fork_risk(after: BoardView, us: chess.Color) -> int:
    """Most material the opponent wins with one knight jump or pawn push forking our pieces."""
    if after.is_check():
        return 0  # they must answer our check first
    them = not us
    worst = 0
    for square in after.pieces(chess.KNIGHT, them):
        if after.is_pinned(them, square):
            continue
        for landing in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[square]):
            if after.piece_at(landing) is None:
                worst = max(
                    worst,
                    _fork_gain(after, us, landing, square, VALUES[chess.KNIGHT], chess.BB_KNIGHT_ATTACKS[landing]),
                )
    step = 8 if them == chess.WHITE else -8
    home = 1 if them == chess.WHITE else 6
    for square in after.pieces(chess.PAWN, them):
        if after.is_pinned(them, square):
            continue
        landing = square + step
        while 0 <= landing < 64 and after.piece_at(landing) is None:
            if 8 <= landing < 56:  # a push to the last rank is a promotion, not a fork
                worst = max(
                    worst,
                    _fork_gain(after, us, landing, square, PAWN, chess.BB_PAWN_ATTACKS[them][landing]),
                )
            if chess.square_rank(square) != home or landing != square + step:
                break
            landing += step  # the double step from the home rank
    return worst
