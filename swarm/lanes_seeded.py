"""The head-start line: lanes, team and rulebook brief for a swarm that grows the
hand-written seed rulebook."""

from __future__ import annotations

RULEBOOK = """\
- Each `src/pypassant/modules/*.py` (except `arbiter.py` and `_helpers.py`) is a rule \
module: `propose(view)` yields `Proposal(move, priority: int, reason: str)`. The reason is \
shown to people playing the engine, so make it plain English.
- `modules/arbiter.py` scores each proposed move: priority + material it captures - \
material the opponent can then win on any one square (static exchange). Checkmate wins; \
draws score by material balance. The highest score is played.
- `src/pypassant/knowledge/` holds plain data tables.
"""

LANES: dict[str, str] = {
    "tactics": (
        "Win material and deliver mate with patterns you can recognise from one move ahead: "
        "forks (one move attacking two valuable targets), pins and skewers, discovered "
        "attacks, removing a defender, and mate-in-2 patterns that can be recognised "
        "statically. Today the engine solves 23% of fork puzzles and 28% of mate-in-2 puzzles."
    ),
    "defense": (
        "Stop losing to what the engine can't see because it never looks at the opponent's "
        "replies: mating threats against our king (back-rank weakness; knight checks next to "
        "a hemmed-in king - we lost a game to Nd6# with our own knights boxing in our king), "
        "forks and pins against our pieces, king shelter (pawn shield, castling, not walking "
        "the king), defending attacked pieces. Express threats as static patterns on the "
        "position after our candidate move."
    ),
    "endgames": (
        "Convert wins and hold draws: mating with K+Q and K+R against a bare king "
        "(endgame_mopup.py), king activity, passed pawns and promotion races (the rule of the "
        "square), rooks behind passed pawns, avoiding stalemate and the 50-move rule when "
        "ahead, opposition in king-and-pawn endings."
    ),
    "positional": (
        "Play better quiet moves when nothing tactical is going on: piece activity and "
        "mobility, development and castling, centre control, rooks on open files and the 7th "
        "rank, outposts, pawn structure (avoid isolated and doubled pawns), keeping good "
        "pieces. These are small priority nudges; many games are decided by quiet moves."
    ),
    "arbiter": (
        "Own modules/arbiter.py: how proposals become one move. Ideas: combine several "
        "modules proposing the same move (today only the best priority counts), better risk "
        "accounting (two pieces attacked at once, pinned defenders, checks), vetoes for "
        "moves that walk into obvious mating patterns, calibrating priorities across "
        "modules. Changes here affect every move, so keep them principled."
    ),
    "steward": (
        "Keep the rulebook lean, fast and correct. Remove rules that don't pull their weight "
        "(measured example: switching off escape_threat scored -1 Elo [-9, +8], so it looks "
        "redundant with the arbiter's risk check), merge duplicates, simplify, speed up slow "
        "rules (faster moves mean more games per test), fix bugs."
    ),
}

TEAM: list[tuple[str, str]] = [
    ("tactics-a", "tactics"),
    ("defense-a", "defense"),
    ("endgames-a", "endgames"),
    ("positional-a", "positional"),
    ("arbiter", "arbiter"),
    ("steward", "steward"),
    ("tactics-b", "tactics"),
    ("defense-b", "defense"),
    ("endgames-b", "endgames"),
    ("positional-b", "positional"),
]
