"""The zero line: lanes, team and rulebook brief for a swarm that starts from an empty
rulebook. Nothing here may describe the head-start line's rules."""

from __future__ import annotations

RULEBOOK = """\
- **The rulebook starts empty.** Every rule in it was written by this swarm. With no \
rules at all, the engine plays a random legal move.
- Each `src/pypassant/modules/*.py` (except `arbiter.py`, and files starting with `_`, \
which are helpers) is a rule module: `propose(view)` yields \
`Proposal(move, priority: int, reason: str)` from `pypassant.runtime.protocol`. The \
reason is shown to people playing the engine, so make it plain English.
- Until someone writes `modules/arbiter.py` (a `choose(view, proposals)` that returns \
one of the proposals), the runtime plays the proposal with the highest priority. Ties go \
to the rule whose file name sorts first. Priorities from different rules compete \
directly, so pick them with the other rules in mind.
- `modules/arbiter.py` belongs to the arbiter lane: agents in other lanes leave it \
alone. When several lanes edited it at once, many of their changes failed to merge. In \
another lane, write your idea as a rule module that proposes moves with the right \
priority.
- `src/pypassant/knowledge/` may hold plain data tables, as Python files: the tests \
refuse JSON and other data files.
- Work only inside your worktree, your notes and your inbox. Don't look at other \
folders, branches or repositories: this experiment is about what the swarm builds on its \
own."""

LANES: dict[str, str] = {
    "tactics": (
        "Win material and deliver mate with patterns you can recognise one move ahead: "
        "captures that come out ahead after all the trades on that square (`view.see`), "
        "checkmate in one, forks, pins and skewers, discovered attacks, removing a "
        "defender. While the rulebook is young, the simplest idea that changes real games "
        "is worth the most."
    ),
    "defense": (
        "Stop losing material and games to things you can check statically on the "
        "position after our candidate move: pieces left where the opponent wins them "
        "(`exchange_value`), attacked pieces that should move or be defended, mate in one "
        "and back-rank threats against our king, king shelter."
    ),
    "positional": (
        "Choose better quiet moves when nothing tactical is going on: development and "
        "castling, centre control, piece activity, pawn structure, rooks on open files. "
        "These are small priority nudges, but most moves of a game are quiet ones."
    ),
    "arbiter": (
        "Own `modules/arbiter.py`, the `choose(view, proposals)` that picks one proposal "
        "(without it, the runtime plays the highest priority). An arbiter can weigh several "
        "rules proposing the same move, account for the risk a move takes, and veto "
        "blunders. Changes here affect every move, so keep them principled. Only arbiter-lane "
        "agents edit this file. Put new logic in a helper module (`modules/_name.py`) and "
        "keep your edit to `arbiter.py` to a line or two, so it stays readable and merges "
        "cleanly."
    ),
    "endgames": (
        "Convert won endings and hold drawn ones: mate with K+Q or K+R against a bare "
        "king, push passed pawns and promote, activate the king, avoid stalemate when "
        "ahead."
    ),
    "steward": (
        "Keep the rulebook lean, fast and correct: remove rules that don't pull their "
        "weight, merge duplicates, simplify, speed up slow rules, fix bugs."
    ),
}

# The roster, in order: a run with --agents N takes the first N. The first six are the
# lanes still finding gains after five hours (the steward had not run yet; tactics and
# defense agents reported their lanes saturated for one-ply rules).
TEAM: list[tuple[str, str]] = [
    ("steward", "steward"),
    ("arbiter", "arbiter"),
    ("arbiter-b", "arbiter"),
    ("endgames-a", "endgames"),
    ("endgames-b", "endgames"),
    ("positional-a", "positional"),
    ("tactics-a", "tactics"),
    ("defense-a", "defense"),
    ("tactics-b", "tactics"),
    ("defense-b", "defense"),
    ("positional-b", "positional"),
    ("tactics-c", "tactics"),
    ("defense-c", "defense"),
]
