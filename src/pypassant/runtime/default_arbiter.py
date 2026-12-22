"""The arbiter the runtime uses when the rulebook has none of its own.

It plays the proposal with the highest priority; ties go to the one proposed first.
A rulebook replaces it by adding `modules/arbiter.py` with its own `choose`.
"""

from __future__ import annotations

from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView


def choose(view: BoardView, proposals: list[Proposal]) -> Proposal | None:
    best: Proposal | None = None
    for p in proposals:
        if best is None or p.priority > best.priority:
            best = p
    return best
