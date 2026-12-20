"""The contract between the runtime and the rulebook.

A *rule module* is any module in ``pypassant.modules`` (not starting with ``_``)
that defines::

    def propose(view: BoardView) -> Iterable[Proposal]: ...

The *arbiter* (``pypassant.modules.arbiter``) defines::

    def choose(view: BoardView, proposals: list[Proposal]) -> Proposal | None: ...

and optionally ``rank(view, proposals) -> list[Ranked]`` for explanations.
"""

from __future__ import annotations

from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class Proposal:
    """A module's suggestion: play `move`, because `reason`.

    `priority` is the module's own sense of how good the idea is; what it means
    exactly is up to the arbiter. `module` is filled in by the runtime.
    """

    move: chess.Move
    priority: int
    reason: str
    module: str = ""


@dataclass(frozen=True)
class Ranked:
    """One line of the arbiter's ranking, used by `pypassant explain`."""

    score: float
    proposal: Proposal
    note: str = ""
