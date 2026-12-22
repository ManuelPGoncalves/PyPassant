"""Stop a checkmate in one: if the opponent threatens to mate us next move, play a move that stops it.

A rule sees the position after one of our moves, but not the opponent's replies,
so this module checks the opponent's options statically. For a position where the
opponent is to move, it looks for a checking move after which our king has no
defence:

* the king has no safe square to step to (a square not held by one of our pieces
  and not covered by an opponent piece once the king has left its square);
* the checking piece cannot be captured by one of our pieces;
* a slider's check cannot be blocked by one of our pieces (or a pawn push).

Left out: discovered checks and the opponent's pinned pieces (a real threat can
be missed, which is the safe side), and our double pawn pushes as blocks (a rare
false alarm). Pins on our side and legality are not checked either.

If we are threatened, the moves that leave no such checking move are proposed at
priority 3000 minus the material the opponent can then win. That is above every
capture and promotion rule, and below a mate of our own (10000). If no move stops
the threat, nothing is proposed here and the other rules decide.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "defense"

#: Priority of a move that stops a mate threat, before the material it still leaves.
STOP_PRIORITY = 3000

_KNIGHT_STEPS = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
_KING_STEPS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
_ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
_DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))


# -- squares ---------------------------------------------------------------------


def _offset(square: int, df: int, dr: int) -> int | None:
    """The square `df` files and `dr` ranks away, or None if that is off the board."""
    f = chess.square_file(square) + df
    r = chess.square_rank(square) + dr
    if 0 <= f < 8 and 0 <= r < 8:
        return r * 8 + f
    return None


def _steps(square: int, offsets: tuple[tuple[int, int], ...]) -> set[int]:
    targets = set()
    for df, dr in offsets:
        target = _offset(square, df, dr)
        if target is not None:
            targets.add(target)
    return targets


def _slide(square: int, directions: tuple[tuple[int, int], ...], occupied: set[int]) -> set[int]:
    """Squares a slider reaches: each ray stops at, and includes, the first occupied square."""
    reached = set()
    for df, dr in directions:
        current = _offset(square, df, dr)
        while current is not None:
            reached.add(current)
            if current in occupied:
                break
            current = _offset(current, df, dr)
    return reached


def _attacks_from(piece_type: int, color: chess.Color, square: int, occupied: set[int]) -> set[int]:
    """Squares a piece of this type and colour on `square` attacks, given the occupied squares."""
    if piece_type == chess.KNIGHT:
        return _steps(square, _KNIGHT_STEPS)
    if piece_type == chess.KING:
        return _steps(square, _KING_STEPS)
    if piece_type == chess.PAWN:
        forward = 1 if color == chess.WHITE else -1
        return _steps(square, ((1, forward), (-1, forward)))
    directions: tuple[tuple[int, int], ...] = ()
    if piece_type in (chess.ROOK, chess.QUEEN):
        directions += _ORTHOGONAL
    if piece_type in (chess.BISHOP, chess.QUEEN):
        directions += _DIAGONAL
    return _slide(square, directions, occupied)


def _lined_up(a: int, b: int) -> bool:
    """Could a piece on `a` give check to `b`? Same rank, file or diagonal, or a knight's jump."""
    df = abs(chess.square_file(a) - chess.square_file(b))
    dr = abs(chess.square_rank(a) - chess.square_rank(b))
    return df == 0 or dr == 0 or df == dr or (df, dr) in ((1, 2), (2, 1))


def _sign(x: int) -> int:
    return (x > 0) - (x < 0)


def _between(a: int, b: int) -> list[int]:
    """Squares strictly between two squares on a line (only used once they are lined up)."""
    df = _sign(chess.square_file(b) - chess.square_file(a))
    dr = _sign(chess.square_rank(b) - chess.square_rank(a))
    squares = []
    current = _offset(a, df, dr)
    while current is not None and current != b:
        squares.append(current)
        current = _offset(current, df, dr)
    return squares


# -- the threat -------------------------------------------------------------------


def _destinations(
    view: BoardView, src: int, piece_type: int, them: chess.Color, occupied: set[int], theirs: set[int]
) -> set[int]:
    """Squares the opponent's piece on `src` can move to (pawns: pushes and captures)."""
    if piece_type == chess.PAWN:
        forward = 1 if them == chess.WHITE else -1
        home = 1 if them == chess.WHITE else 6
        targets = set()
        one = _offset(src, 0, forward)
        if one is not None and one not in occupied:
            targets.add(one)
            two = _offset(src, 0, 2 * forward)
            if chess.square_rank(src) == home and two is not None and two not in occupied:
                targets.add(two)
        targets.update(sq for sq in view.attacks(src) if sq in occupied and sq not in theirs)
        return targets
    return {sq for sq in view.attacks(src) if sq not in theirs}


def _mates(
    pieces: dict[int, tuple[chess.Color, int]],
    them: chess.Color,
    us: chess.Color,
    king: int,
    src: int,
    dst: int,
    moved: int,
) -> bool:
    """True if the opponent's piece moving from `src` to `dst` checks our king and leaves no defence."""
    occupied = set(pieces)
    occupied_after = (occupied - {src}) | {dst}
    if king not in _attacks_from(moved, them, dst, occupied_after):
        return False

    ours = {sq: pt for sq, (color, pt) in pieces.items() if color == us and sq != dst}
    theirs = {sq: pt for sq, (color, pt) in pieces.items() if color == them and sq != src}
    theirs[dst] = moved
    occupied_without_king = occupied_after - {king}

    # 1. The king can step away: to a square not held by our piece and not covered by theirs.
    covered: set[int] = set()
    for sq, pt in theirs.items():
        covered |= _attacks_from(pt, them, sq, occupied_without_king)
    for step in _steps(king, _KING_STEPS):
        if step not in ours and step not in covered:
            return False

    # 2. One of our pieces (not the king) captures the checker. Pawns capture diagonally.
    attacks_by_piece: list[tuple[int, set[int]]] = []
    for sq, pt in ours.items():
        if pt != chess.KING:
            attacks_by_piece.append((pt, _attacks_from(pt, us, sq, occupied_after)))
    if any(dst in reach for _, reach in attacks_by_piece):
        return False

    # 3. A slider's check can be blocked: one of our pieces moves onto a square in between.
    if moved in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        pawn_forward = 1 if us == chess.WHITE else -1
        for block in _between(dst, king):
            if any(pt != chess.PAWN and block in reach for pt, reach in attacks_by_piece):
                return False
            behind = _offset(block, 0, -pawn_forward)
            if behind is not None and ours.get(behind) == chess.PAWN:
                return False
    return True


def _moved_type(piece_type: int, them: chess.Color, dst: int) -> int:
    """The piece that stands on `dst` after the move. A pawn that promotes is taken as a queen."""
    last_rank = 7 if them == chess.WHITE else 0
    if piece_type == chess.PAWN and chess.square_rank(dst) == last_rank:
        return chess.QUEEN
    return piece_type


def _mate_threat(view: BoardView, them: chess.Color) -> bool:
    """True if the side `them` has a checking move that mates our king, if it moved now."""
    us = not them
    king = view.king(us)
    if king is None:
        return False
    pieces = {sq: (piece.color, piece.piece_type) for sq, piece in view.piece_map().items()}
    occupied = set(pieces)
    theirs = {sq for sq, (color, _) in pieces.items() if color == them}
    for src in theirs:
        piece_type = pieces[src][1]
        if piece_type == chess.KING:
            continue  # a king never gives check
        if view.is_pinned(them, src):
            continue  # a pinned piece may not be able to move at all: leave it out
        for dst in _destinations(view, src, piece_type, them, occupied, theirs):
            if not _lined_up(dst, king):
                continue
            moved = _moved_type(piece_type, them, dst)
            if _mates(pieces, them, us, king, src, dst, moved):
                return True
    return False


def _most_lost(view: BoardView, us: chess.Color) -> int:
    """The most the opponent can win by capturing one of our pieces, if they move in `view`."""
    them = not us
    worst = 0
    for square in view.occupied_by(us):
        if view.is_attacked_by(them, square):
            worst = max(worst, view.exchange_value(square, by=them))
    return worst


def propose(view: BoardView) -> Iterator[Proposal]:
    us = view.turn
    them = not us
    if not _mate_threat(view, them):
        return
    for move in view.legal_moves:
        after = view.after(move)
        # In check, the opponent must answer the check, so it is not a free threat.
        if after.is_check() or not _mate_threat(after, them):
            left = _most_lost(after, us)
            yield Proposal(
                move,
                STOP_PRIORITY - left,
                "stops the opponent's checkmate in one: after this move no check they have "
                "leaves our king without a defence",
            )
