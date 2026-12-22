"""Turns a position into a move: ask the modules, let the arbiter pick, check it."""

from __future__ import annotations

import random
import time
import traceback
from dataclasses import dataclass, field
from types import ModuleType

import chess
import chess.polyglot

from pypassant.runtime.loader import MODULE_BUDGET_S, ModuleReport, RuleModule, discover, gather
from pypassant.runtime.protocol import Proposal, Ranked
from pypassant.runtime.view import BoardView


@dataclass
class Decision:
    move: chess.Move
    module: str
    reason: str
    priority: int
    fallback: bool
    elapsed: float
    proposals: list[Proposal] = field(default_factory=list)
    report: ModuleReport = field(default_factory=ModuleReport)
    arbiter_error: str = ""

    def explanation(self) -> str:
        return f"chosen-by {self.module}: {self.reason}"


class Engine:
    def __init__(
        self,
        package: str = "pypassant.modules",
        *,
        modules: list[RuleModule] | None = None,
        arbiter: ModuleType | object | None = None,
        budget_s: float = MODULE_BUDGET_S,
    ) -> None:
        if modules is None or arbiter is None:
            found_modules, found_arbiter = discover(package)
            modules = found_modules if modules is None else modules
            arbiter = found_arbiter if arbiter is None else arbiter
        self.modules = modules
        self.arbiter = arbiter
        self.budget_s = budget_s

    def choose(self, board: chess.Board) -> Decision:
        start = time.perf_counter()
        legal = sorted(board.legal_moves, key=lambda m: m.uci())
        if not legal:
            raise ValueError("no legal moves: the game is over")
        view = BoardView(board.copy(stack=True))
        proposals, report = gather(view, self.modules, self.budget_s)

        chosen: Proposal | None = None
        arbiter_error = ""
        try:
            chosen = self.arbiter.choose(view, proposals)
        except Exception:
            arbiter_error = traceback.format_exc(limit=4)
        if chosen is not None and chosen.move not in legal:
            arbiter_error = arbiter_error or f"arbiter chose illegal move {chosen.move.uci()}"
            chosen = None

        if chosen is None:
            # A random legal move, but the same one every time in this position, so
            # games stay reproducible. With an empty rulebook this is a random mover.
            rng = random.Random(chess.polyglot.zobrist_hash(board))
            return Decision(
                move=rng.choice(legal),
                module="runtime",
                reason=(
                    "fallback: the arbiter made no valid choice, so a random legal move"
                    if proposals or arbiter_error
                    else "no rule proposed a move, so a random legal move"
                ),
                priority=0,
                fallback=True,
                elapsed=time.perf_counter() - start,
                proposals=proposals,
                report=report,
                arbiter_error=arbiter_error,
            )
        return Decision(
            move=chosen.move,
            module=chosen.module or "arbiter",
            reason=chosen.reason,
            priority=chosen.priority,
            fallback=False,
            elapsed=time.perf_counter() - start,
            proposals=proposals,
            report=report,
        )

    def rank(self, board: chess.Board) -> list[Ranked]:
        """The arbiter's full ranking of every proposal (for explanations)."""
        view = BoardView(board.copy(stack=True))
        proposals, _ = gather(view, self.modules, self.budget_s)
        rank = getattr(self.arbiter, "rank", None)
        if callable(rank):
            return list(rank(view, proposals))
        return [Ranked(p.priority, p) for p in sorted(proposals, key=lambda p: -p.priority)]
