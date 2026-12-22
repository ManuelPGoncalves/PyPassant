"""Piece activity in quiet positions: rooks to open files, minor pieces to more room.

Quiet moves only (captures belong to the tactical rules), and each candidate must
pass the static exchange check, ``view.see(move) >= 0``, so a piece is never
offered to a cheaper attacker on its new square.

* Rook: onto an open file (no pawns of either colour) scores 40, onto a
  semi-open file (no pawn of its own side) 30. Only when that file is more open
  than the one the rook leaves, so rooks do not shuffle along one file.
* Knight, bishop or queen: squares it attacks after the move, minus squares it
  attacks now, counting only squares its own side does not occupy. A gain of at
  least 2 scores 10 plus 3 per square (at most 30). The queen scores at most 20
  and only after the opening, where ``development`` decides.
"""

from __future__ import annotations

from collections.abc import Iterator

import chess

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

LANE = "positional"

ROOK_OPEN_FILE = 40
ROOK_SEMI_OPEN_FILE = 30
MOBILITY_BASE = 10
MOBILITY_STEP = 3  # priority per extra square the piece reaches
MOBILITY_CAP = 30
QUEEN_CAP = 20
MIN_GAIN = 2
#: The queen stays home during the opening; `development` handles that phase.
LAST_OPENING_MOVE = 12

_FILES = "abcdefgh"
_NAMES = {chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.QUEEN: "queen"}


def propose(view: BoardView) -> Iterator[Proposal]:
    for move in view.legal_moves:
        if view.is_capture(move) or move.promotion or view.is_castling(move):
            continue  # captures, promotions and castling belong to other rules
        piece = view.piece_type_at(move.from_square)
        if piece == chess.ROOK:
            found = _rook_to_file(view, move)
        elif piece in _NAMES:
            found = _more_room(view, move, piece)
        else:
            found = None  # pawns and the king are left to other rules
        if found is None or view.see(move) < 0:
            continue
        if view.after(move).is_stalemate():
            continue  # a stalemate is a draw, whatever the move's activity
        yield Proposal(move, *found)


def _pawns_on_file(view: BoardView, file: int, color: chess.Color) -> bool:
    return any(chess.square_file(square) == file for square in view.pieces(chess.PAWN, color))


def _openness(view: BoardView, file: int, us: chess.Color) -> int:
    """2 for an open file (no pawns at all), 1 for semi-open (none of ours), else 0."""
    if _pawns_on_file(view, file, us):
        return 0
    return 1 if _pawns_on_file(view, file, not us) else 2


def _rook_to_file(view: BoardView, move: chess.Move) -> tuple[int, str] | None:
    us = view.turn
    here = _openness(view, chess.square_file(move.from_square), us)
    file = chess.square_file(move.to_square)
    there = _openness(view, file, us)
    if there <= here:
        return None  # not an improvement in the rook's file
    name = _FILES[file]
    if there == 2:
        return ROOK_OPEN_FILE, f"put the rook on the open {name}-file, where no pawns block it"
    return ROOK_SEMI_OPEN_FILE, f"put the rook on the semi-open {name}-file, with no pawn of its own on it"


def _more_room(view: BoardView, move: chess.Move, piece: chess.PieceType) -> tuple[int, str] | None:
    us = view.turn
    if piece == chess.QUEEN and view.fullmove_number <= LAST_OPENING_MOVE:
        return None
    before = view.attacks(move.from_square) & ~view.occupied_by(us)
    after = view.after(move)
    now = after.attacks(move.to_square) & ~after.occupied_by(us)
    gain = len(now) - len(before)
    if gain < MIN_GAIN:
        return None
    cap = QUEEN_CAP if piece == chess.QUEEN else MOBILITY_CAP
    priority = min(cap, MOBILITY_BASE + MOBILITY_STEP * gain)
    reason = (
        f"move the {_NAMES[piece]} from {chess.square_name(move.from_square)} to "
        f"{chess.square_name(move.to_square)}: it reaches {gain} more squares"
    )
    return priority, reason
