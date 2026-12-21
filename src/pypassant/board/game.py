"""One game against pypassant, as the browser board sees it.

The server keeps the only copy of the game: the page sends moves and draws
whatever state comes back, so all the chess rules live in python-chess.
"""

from __future__ import annotations

import ast
import datetime
import importlib
import math
from pathlib import Path

import chess
import chess.pgn

from pypassant.play import parse_move
from pypassant.runtime.engine import Engine

#: How many of the arbiter's candidates the page lists under each move.
RANKING_SIZE = 5

_DRAWS = {
    chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "insufficient material",
    chess.Termination.THREEFOLD_REPETITION: "threefold repetition",
    chess.Termination.FIVEFOLD_REPETITION: "fivefold repetition",
    chess.Termination.FIFTY_MOVES: "the fifty-move rule",
    chess.Termination.SEVENTYFIVE_MOVES: "the 75-move rule",
}


class GameError(ValueError):
    """A request the game can't carry out: an illegal move, nothing to undo..."""


def _name(color: chess.Color) -> str:
    return "white" if color == chess.WHITE else "black"


def count_ifs(source: str) -> int:
    """If statements in Python source, counted like bench/ifcount.py: every if and
    elif, conditional expression, comprehension filter and match case."""
    ifs = 0
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.If | ast.IfExp | ast.match_case):
            ifs += 1
        elif isinstance(node, ast.comprehension):
            ifs += len(node.ifs)
    return ifs


def rulebook_files(package: str = "pypassant.modules") -> dict[str, Path]:
    """The rulebook's Python files by module name (rules, the arbiter and helpers)."""
    root = Path(importlib.import_module(package).__file__).parent
    return {path.stem: path for path in sorted(root.glob("*.py")) if path.stem != "__init__"}


def rulebook_stats(package: str = "pypassant.modules") -> dict:
    """How many rules and if statements the rulebook has, and its file names."""
    files = rulebook_files(package)
    return {
        "rules": sum(1 for name in files if not name.startswith("_") and name != "arbiter"),
        "ifs": sum(count_ifs(path.read_text(encoding="utf-8")) for path in files.values()),
        "files": sorted(files),
    }


def rule_source(name: str, package: str = "pypassant.modules") -> dict:
    """One rulebook file's source, for the page's "show me the rule" view."""
    path = rulebook_files(package).get(name)  # only names from the rulebook: no paths
    if path is None:
        raise GameError(f"no rule called {name}")
    source = path.read_text(encoding="utf-8")
    return {
        "name": name,
        "path": f"src/pypassant/modules/{path.name}",
        "source": source,
        "ifs": count_ifs(source),
        "lines": len(source.splitlines()),
    }


def ranking(engine: Engine, board: chess.Board, top: int = RANKING_SIZE) -> list[dict]:
    """The arbiter's best candidates in this position, best first."""
    try:
        lines = engine.rank(board)[:top]
    except Exception:  # a broken arbiter should not take the page down with it
        return []
    return [
        {
            "uci": line.proposal.move.uci(),
            "san": board.san(line.proposal.move),
            "module": line.proposal.module,
            "reason": line.proposal.reason,
            "priority": line.proposal.priority,
            "note": line.note,
            "score": round(line.score) if math.isfinite(line.score) else None,
        }
        for line in lines
    ]


class Game:
    def __init__(
        self,
        color: str = "white",
        *,
        start_fen: str | None = None,
        engine: Engine | None = None,
    ) -> None:
        self.engine = engine or Engine()
        self.start_fen = start_fen
        self.rulebook = rulebook_stats()
        self.new(color)

    # -- requests -------------------------------------------------------------

    def new(self, color: str = "white") -> list[dict]:
        """Start over. Returns the states to show: the start, then pypassant's
        first move if it has the first move."""
        if color not in ("white", "black"):
            raise GameError("color must be white or black")
        try:
            board = chess.Board(self.start_fen) if self.start_fen else chess.Board()
        except ValueError as exc:
            raise GameError(f"bad FEN: {exc}") from None
        if not board.is_valid():
            raise GameError("that FEN is not a legal position")
        self.you = chess.WHITE if color == "white" else chess.BLACK
        self.board = board
        self.start = board.copy(stack=False)
        #: One entry per move played: pypassant's explanation, or None for your moves.
        self.notes: list[dict | None] = []
        return self._advance()

    def move(self, text: str) -> list[dict]:
        """Play your move (SAN or UCI). Returns the position after it, then after
        pypassant's reply (unless your move ended the game)."""
        if self.over:
            raise GameError("the game is over: start a new one")
        if self.board.turn != self.you:
            raise GameError("it's pypassant's turn")
        move = parse_move(self.board, str(text))
        if move is None:
            raise GameError(f"{text} isn't a legal move here")
        self.board.push(move)
        self.notes.append(None)
        return self._advance()

    def undo(self) -> list[dict]:
        """Take back your last move and pypassant's reply to it."""
        plies = self._undo_plies()
        if not plies:
            raise GameError("nothing to undo")
        for _ in range(plies):
            self.board.pop()
            self.notes.pop()
        return [self.state()]

    def hint(self) -> dict:
        """What pypassant would play in your place, and what else it weighed."""
        if self.over or self.board.turn != self.you:
            raise GameError("hints are for your turn")
        return {"ranking": ranking(self.engine, self.board)}

    # -- state ----------------------------------------------------------------

    @property
    def over(self) -> bool:
        return self.board.is_game_over(claim_draw=True)

    def _advance(self) -> list[dict]:
        states = [self.state()]
        if not self.over and self.board.turn != self.you:
            before = self.board.copy()
            decision = self.engine.choose(self.board)
            self.notes.append(
                {
                    "san": before.san(decision.move),
                    "uci": decision.move.uci(),
                    "module": decision.module,
                    "reason": decision.reason,
                    "ranking": ranking(self.engine, before),
                }
            )
            self.board.push(decision.move)
            states.append(self.state())
        return states

    def _undo_plies(self) -> int:
        # Your turn: take back pypassant's reply and your move. pypassant's turn
        # can only mean your move ended the game: take back just that move.
        plies = 2 if self.board.turn == self.you else 1
        return plies if len(self.board.move_stack) >= plies else 0

    def state(self) -> dict:
        board = self.board
        over = self.over
        outcome = board.outcome(claim_draw=True) if over else None
        yours = not over and board.turn == self.you

        replay = self.start.copy()
        moves = []
        for move, note in zip(board.move_stack, self.notes, strict=True):
            entry = {"san": replay.san(move), "uci": move.uci(), "by": "you"}
            if note is not None:
                entry.update(by="pypassant", module=note["module"], reason=note["reason"])
            moves.append(entry)
            replay.push(move)

        return {
            "fen": board.fen(),
            "you": _name(self.you),
            "turn": _name(board.turn),
            "legal": sorted(m.uci() for m in board.legal_moves) if yours else [],
            "moves": moves,
            "start_fen": self.start.fen(),
            "first_number": self.start.fullmove_number,
            "first_turn": _name(self.start.turn),
            "last": board.peek().uci() if board.move_stack else None,
            "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
            "over": over,
            "result": outcome.result() if outcome else None,
            "message": self._message(outcome, yours),
            "why": next((n for n in reversed(self.notes) if n is not None), None),
            "can_undo": bool(self._undo_plies()),
            "pgn": self._pgn(outcome),
            "rulebook": self.rulebook,
        }

    def _message(self, outcome: chess.Outcome | None, yours: bool) -> str:
        if outcome is not None:
            if outcome.winner is None:
                return f"Draw by {_DRAWS.get(outcome.termination, 'agreement')}."
            who = "You win" if outcome.winner == self.you else "pypassant wins"
            if outcome.termination == chess.Termination.CHECKMATE:
                return f"Checkmate. {who}."
            return f"{who} ({outcome.termination.name.replace('_', ' ').lower()})."
        if yours:
            return "Your move. You're in check." if self.board.is_check() else "Your move."
        return "pypassant is thinking…"

    def _pgn(self, outcome: chess.Outcome | None) -> str:
        game = chess.pgn.Game.from_board(self.board)
        game.headers["Event"] = "pypassant board"
        game.headers["Site"] = "local"
        game.headers["Date"] = datetime.date.today().strftime("%Y.%m.%d")
        game.headers["White"] = "You" if self.you == chess.WHITE else "pypassant"
        game.headers["Black"] = "pypassant" if self.you == chess.WHITE else "You"
        game.headers["Result"] = outcome.result() if outcome else "*"
        return str(game)
