"""Take free material: a capture or promotion that wins material after all the trades.

Uses the runtime's static exchange evaluation (``view.see``), which plays out every
recapture on the destination square with each side choosing its cheapest piece. A
move is proposed only when the net balance is positive, so a defended piece that
costs more than it wins is never grabbed. Priority is the net gain in centipawns.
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
    for move in view.legal_moves:
        if not (view.is_capture(move) or move.promotion):
            continue  # a quiet move cannot win material on its square
        gain = view.see(move)
        if gain > 0:
            yield Proposal(move, gain, _reason(view, move, gain))


def _reason(view: BoardView, move: chess.Move, gain: int) -> str:
    square = chess.square_name(move.to_square)
    parts = []
    if view.is_en_passant(move):
        parts.append("takes the pawn en passant")
    else:
        victim = view.piece_type_at(move.to_square)
        if victim is not None:
            parts.append(f"takes the {_NAMES[victim]} on {square}")
    if move.promotion:
        parts.append(f"promotes to a {_NAMES[move.promotion]}")
    return f"{' and '.join(parts)}: wins {gain} centipawns on {square} after all recaptures"
