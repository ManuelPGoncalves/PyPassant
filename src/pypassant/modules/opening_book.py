"""If the game is still in a known opening line, follow the book."""

import chess

from pypassant.knowledge.openings import BOOK
from pypassant.runtime.protocol import Proposal

LANE = "openings"


def propose(view):
    if view.root_fen() != chess.STARTING_FEN:
        return
    replies = BOOK.get(view.moves_played())
    if not replies:
        return
    legal = {m.uci(): m for m in view.legal_moves}
    for rank, uci in enumerate(replies):
        move = legal.get(uci)
        if move is not None:
            yield Proposal(move, 60 - rank, f"{view.san(move)} is book")
