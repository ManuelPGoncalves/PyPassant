"""Small git helpers with retries for the lock contention of many worktrees."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from swarm.config import REPO

_TRANSIENT = ("index.lock", "cannot lock ref", "Unable to create", "packed-refs")


class GitError(RuntimeError):
    pass


def git(*args: str, cwd: Path = REPO, check: bool = True, env: dict | None = None) -> str:
    for attempt in range(5):
        proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env)
        if proc.returncode == 0 or not check:
            return proc.stdout.strip()
        if any(t in proc.stderr for t in _TRANSIENT) and attempt < 4:
            time.sleep(0.5 * (attempt + 1))
            continue
        raise GitError(f"git {' '.join(args)} failed in {cwd}:\n{proc.stderr.strip()}")
    raise AssertionError("unreachable")


def rev(ref: str, cwd: Path = REPO) -> str:
    return git("rev-parse", ref, cwd=cwd)


def branch_exists(name: str) -> bool:
    return bool(git("branch", "--list", name))
