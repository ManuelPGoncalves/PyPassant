"""BoardView: the only window a rule module has onto the game.

Rules of the experiment, enforced here:

* A module sees the current position (the *root* view).
* It may look at the position after one of its own candidate moves with
  ``view.after(move)``. That is the whole lookahead: an after-view cannot look
  further (``after`` and ``legal_moves`` raise ``LookaheadError``), so nothing can
  enumerate the opponent's replies.
* Everything else is a static query: piece placement, attacks, pins, check,
  checkmate, stalemate, material, and static exchange evaluation (SEE, the
  standard "who wins the trade on this one square" arithmetic).

There is no search tree here, and no learned weights anywhere.
"""

from __future__ import annotations

import chess

#: Fixed piece values used by the runtime's own static exchange evaluation.
#: (The rulebook keeps its own, editable values in ``pypassant.knowledge``.)
SEE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


class LookaheadError(RuntimeError):
    """Raised when a module tries to look further than one ply."""


def _see_gain(board: chess.Board, square: chess.Square) -> int:
    """Best material the side to move can win by starting captures on `square`.

    Each side recaptures with its least valuable piece and may stop at any time,
    so the result is never negative. Pins and x-rays are respected because only
    legal captures are considered.
    """
    target = board.piece_at(square)
    if target is None or target.color == board.turn or target.piece_type == chess.KING:
        return 0
    attackers = board.attackers_mask(board.turn, square)
    if not attackers:
        return 0  # every legal capture on `square` comes from an attacker
    # The least valuable piece that can legally capture. Piece types are tried in
    # order of value; within a type, generation order decides, as min() over all
    # legal captures would.
    move = None
    for piece_type in _BY_VALUE:
        movers = attackers & board.pieces_mask(piece_type, board.turn)
        if not movers:
            continue
        captures = board.generate_legal_captures(from_mask=movers, to_mask=chess.BB_SQUARES[square])
        move = min(captures, key=_prefer_queen_promotion, default=None)
        if move is not None:
            break
    if move is None:
        return 0
    gain = SEE_VALUES[target.piece_type]
    if move.promotion:
        gain += SEE_VALUES[move.promotion] - SEE_VALUES[chess.PAWN]
    # If nothing of theirs can reach the square once our piece has left its own,
    # there is no recapture to play out.
    if not board.attackers_mask(
        not board.turn, square, board.occupied & ~chess.BB_SQUARES[move.from_square]
    ):
        return gain
    board.push(move)
    try:
        gain -= _see_gain(board, square)
    finally:
        board.pop()
    return max(0, gain)


#: Capturing piece types from least to most valuable by SEE_VALUES (the king counts 0).
_BY_VALUE = sorted(SEE_VALUES, key=SEE_VALUES.__getitem__)


def _prefer_queen_promotion(move: chess.Move) -> int:
    return -(move.promotion or 0)


class BoardView:
    """Read-only view of a position. See the module docstring for the rules."""

    __slots__ = ("_board", "_depth", "_after_cache", "_legal", "_origin", "_exchange_cache")

    def __init__(self, board: chess.Board, *, _depth: int = 0) -> None:
        self._board = board
        self._depth = _depth
        self._after_cache: dict[chess.Move, BoardView] = {}
        self._legal: tuple[chess.Move, ...] | None = None
        #: For an after-view: the root view and the move that led here.
        self._origin: tuple[BoardView, chess.Move] | None = None
        self._exchange_cache: dict[tuple[chess.Square, chess.Color], int] = {}

    # -- lookahead (root only) ------------------------------------------------

    @property
    def is_root(self) -> bool:
        """True for the current position, False for a position after a candidate move."""
        return self._depth == 0

    def _require_root(self, what: str) -> None:
        if self._depth != 0:
            raise LookaheadError(
                f"{what} is only available on the current position: "
                "rules may look one move ahead, never further"
            )

    @property
    def legal_moves(self) -> tuple[chess.Move, ...]:
        """Legal moves in the current position (root view only)."""
        self._require_root("legal_moves")
        if self._legal is None:
            self._legal = tuple(self._board.legal_moves)
        return self._legal

    def after(self, move: chess.Move) -> BoardView:
        """The position after one of our legal moves (root view only, cached)."""
        self._require_root("after()")
        view = self._after_cache.get(move)
        if view is None:
            if move not in self.legal_moves:
                raise ValueError(f"illegal move {move.uci()} in {self._board.fen()}")
            # Copy only the moves since the last capture or pawn move: repetition
            # checks never look further back, and copying a long game's whole move
            # history for every candidate move was a large share of the engine's time.
            # root_fen() and moves_played() still see the whole game via _origin.
            board = self._board.copy(stack=self._board.halfmove_clock + 1)
            board.push(move)
            view = BoardView(board, _depth=1)
            view._origin = (self, move)
            self._after_cache[move] = view
        return view

    # -- the position -----------------------------------------------------------

    @property
    def turn(self) -> chess.Color:
        return self._board.turn

    @property
    def fullmove_number(self) -> int:
        return self._board.fullmove_number

    @property
    def halfmove_clock(self) -> int:
        return self._board.halfmove_clock

    @property
    def ep_square(self) -> chess.Square | None:
        return self._board.ep_square

    def fen(self) -> str:
        return self._board.fen()

    def board_fen(self) -> str:
        return self._board.board_fen()

    def epd(self) -> str:
        return self._board.epd()

    def root_fen(self) -> str:
        """FEN of the position the game started from."""
        if self._origin is not None:
            return self._origin[0].root_fen()
        return self._board.root().fen()

    def moves_played(self) -> tuple[str, ...]:
        """Moves played so far (UCI strings), from the game's starting position."""
        if self._origin is not None:
            root, move = self._origin
            return root.moves_played() + (move.uci(),)
        return tuple(m.uci() for m in self._board.move_stack)

    def piece_at(self, square: chess.Square) -> chess.Piece | None:
        return self._board.piece_at(square)

    def piece_type_at(self, square: chess.Square) -> chess.PieceType | None:
        return self._board.piece_type_at(square)

    def color_at(self, square: chess.Square) -> chess.Color | None:
        return self._board.color_at(square)

    def pieces(self, piece_type: chess.PieceType, color: chess.Color) -> chess.SquareSet:
        return self._board.pieces(piece_type, color)

    def piece_map(self) -> dict[chess.Square, chess.Piece]:
        return self._board.piece_map()

    def king(self, color: chess.Color) -> chess.Square | None:
        return self._board.king(color)

    def occupied_by(self, color: chess.Color) -> chess.SquareSet:
        return chess.SquareSet(self._board.occupied_co[color])

    def has_castling_rights(self, color: chess.Color) -> bool:
        return self._board.has_castling_rights(color)

    def material(self, color: chess.Color) -> int:
        """Material of `color` using the runtime's fixed values."""
        return sum(
            SEE_VALUES[pt] * len(self._board.pieces(pt, color))
            for pt in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        )

    # -- attacks ------------------------------------------------------------------

    def attackers(self, color: chess.Color, square: chess.Square) -> chess.SquareSet:
        return self._board.attackers(color, square)

    def attacks(self, square: chess.Square) -> chess.SquareSet:
        return self._board.attacks(square)

    def is_attacked_by(self, color: chess.Color, square: chess.Square) -> bool:
        return self._board.is_attacked_by(color, square)

    def is_pinned(self, color: chess.Color, square: chess.Square) -> bool:
        return self._board.is_pinned(color, square)

    # -- game state ---------------------------------------------------------------

    def is_check(self) -> bool:
        return self._board.is_check()

    def is_checkmate(self) -> bool:
        return self._board.is_checkmate()

    def is_stalemate(self) -> bool:
        return self._board.is_stalemate()

    def is_insufficient_material(self) -> bool:
        return self._board.is_insufficient_material()

    def is_repetition(self, count: int = 3) -> bool:
        return self._board.is_repetition(count)

    # -- facts about one of our moves (root view only) ----------------------------

    def is_capture(self, move: chess.Move) -> bool:
        self._require_root("is_capture()")
        return self._board.is_capture(move)

    def is_castling(self, move: chess.Move) -> bool:
        self._require_root("is_castling()")
        return self._board.is_castling(move)

    def is_en_passant(self, move: chess.Move) -> bool:
        self._require_root("is_en_passant()")
        return self._board.is_en_passant(move)

    def gives_check(self, move: chess.Move) -> bool:
        self._require_root("gives_check()")
        return self._board.gives_check(move)

    def san(self, move: chess.Move) -> str:
        self._require_root("san()")
        return self._board.san(move)

    # -- static exchange evaluation -------------------------------------------------

    def see(self, move: chess.Move) -> int:
        """Material balance of playing `move` if both sides then trade optimally
        on its destination square. Negative means the move loses material.
        Root view only."""
        self._require_root("see()")
        board = self._board
        gain = 0
        if board.is_en_passant(move):
            gain = SEE_VALUES[chess.PAWN]
        else:
            captured = board.piece_type_at(move.to_square)
            if captured is not None:
                gain = SEE_VALUES[captured]
        if move.promotion:
            gain += SEE_VALUES[move.promotion] - SEE_VALUES[chess.PAWN]
        scratch = board.copy(stack=False)
        scratch.push(move)
        return gain - _see_gain(scratch, move.to_square)

    def exchange_value(self, square: chess.Square, by: chess.Color | None = None) -> int:
        """Material `by` (default: side to move) would win by starting a capture
        sequence on `square` right now. 0 if nothing is to be won there."""
        side = self._board.turn if by is None else by
        key = (square, side)
        cached = self._exchange_cache.get(key)
        if cached is None:  # a view never changes, so neither does the answer
            scratch = self._board.copy(stack=False)
            if side != scratch.turn:
                scratch.turn = side
                scratch.ep_square = None
            cached = self._exchange_cache[key] = _see_gain(scratch, square)
        return cached
