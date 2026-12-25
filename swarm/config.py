"""Settings, lanes and paths for the swarm."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[1]
PYTHON = REPO / ".venv" / "bin" / "python"
ALLOWED_PATHS = ("src/pypassant/modules/", "src/pypassant/knowledge/")
HIDDEN_PUZZLES = REPO / "bench" / "puzzles" / "lichess_sample.csv"

#: Each line is one approach, grown on its own integration branch of the same name.
#: head-start grows the hand-written seed; zero starts from an empty rulebook.
LINES = ("head-start", "zero")


def default_home(line: str) -> Path:
    """Where a line's swarm keeps its worktrees and state."""
    return REPO.parent / ("pypassant-swarm" if line == "head-start" else f"pypassant-swarm-{line}")


def line_profile(line: str) -> ModuleType:
    """The lane notes, team and rulebook brief of a line."""
    if line == "zero":
        from swarm import lanes_zero as profile
    else:
        from swarm import lanes_seeded as profile
    return profile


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


#: How commits credit each model.
MODEL_NAMES = {
    "claude-haiku-5-5": "Claude Haiku 5.5",
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "claude-opus-5-5": "Claude Opus 5.5",
}


@dataclass
class Settings:
    line: str = "head-start"
    home: Path | None = None  # default_home(line)
    agents: int = 10
    team: tuple[str, ...] = ()  # agents by name from the line's roster (instead of the first N)
    judge_only: bool = False  # judge the queue, start no agents
    requeue: tuple[int, ...] = ()  # past verdicts to judge again, under fresh ids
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

    def __post_init__(self) -> None:
        if self.line not in LINES:
            raise ValueError(f"unknown line {self.line!r}: choose from {', '.join(LINES)}")
        if self.home is None:
            self.home = default_home(self.line)

    @property
    def integration(self) -> str:
        """The branch this line's merges land on."""
        return self.line

    @property
    def zero(self) -> bool:
        return self.line == "zero"

    def agent_branch(self, agent: str) -> str:
        return f"agents/{self.line}/{agent}"

    @property
    def reference(self) -> Path | None:
        """A fixed engine the zero line is measured against after each merge: the
        head-start line's generation 0, the hand-written seed. It lives in the other
        line's home, which the zero line's agents are not allowed to read."""
        if not self.zero:
            return None
        tree = default_home("head-start") / "worktrees" / "seed"
        return tree if (tree / "src" / "pypassant").exists() else None

    @property
    def state(self) -> Path:
        return self.home / "state"

    @property
    def worktrees(self) -> Path:
        return self.home / "worktrees"
