"""Settings, lanes and paths for the swarm."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PYTHON = REPO / ".venv" / "bin" / "python"
INTEGRATION = "swarm/main"
ALLOWED_PATHS = ("src/pypassant/modules/", "src/pypassant/knowledge/")
HIDDEN_PUZZLES = REPO / "bench" / "puzzles" / "lichess_sample.csv"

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


def find_claude() -> str:
    """The newest Claude Code binary: the VS Code extension's, else `claude` on PATH."""
    best: tuple[tuple[int, ...], Path] | None = None
    for path in Path.home().glob(
        ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude"
    ):
        match = re.search(r"claude-code-(\d+(?:\.\d+)+)", str(path))
        if match:
            version = tuple(int(x) for x in match.group(1).split("."))
            if best is None or version > best[0]:
                best = (version, path)
    if best is not None:
        return str(best[1])
    found = shutil.which("claude")
    if not found:
        raise SystemExit("could not find the claude binary; pass --claude-bin")
    return found


@dataclass
class Settings:
    home: Path = field(default_factory=lambda: REPO.parent / "pypassant-swarm")
    agents: int = 10
    model: str = "claude-haiku-5-5"
    effort: str = "xhigh"
    hours: float = 8.0
    plateau: int = 25  # stop after this many rejections in a row
    max_sessions: int = 400  # total agent sessions, all agents together
    session_timeout: int = 45 * 60
    idle_cooldown: int = 5 * 60  # wait after a session that submitted nothing
    sprt_pairs: int = 1500
    elo0: float = 0.0
    # +20 while merged changes are worth +15 to +65 Elo: about 4x fewer games per verdict
    # than +10. Lower it (--elo1 10, then 5) once the easy gains are gone, as Fishtest does.
    elo1: float = 20.0
    steward_elo0: float = -6.0
    steward_elo1: float = 2.0
    concurrency: int = 7
    seed_pairs: int = 200
    claude_bin: str = ""
    fake: bool = False  # scripted agents instead of Claude (for testing the plumbing)
    api_key: bool = False  # bill ANTHROPIC_API_KEY instead of the `claude` login

    @property
    def state(self) -> Path:
        return self.home / "state"

    @property
    def worktrees(self) -> Path:
        return self.home / "worktrees"
