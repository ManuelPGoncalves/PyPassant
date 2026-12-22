#!/usr/bin/env python3
"""Your changes so far: changed and new files, then the diff of the changed ones.

    .venv/bin/python swarm/tools/changes.py

Zero-line agents have no git (a git command could read the other line's rules from
the shared repository), so this shows the one thing they need git for. It takes no
arguments: it always compares your working tree with the rulebook you started from.
New files are listed but not diffed: open them with Read.
"""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    return done.stdout + done.stderr


def main() -> None:
    status = git("status", "--short", "--untracked-files=all", "--", "src")
    print(status.rstrip() or "No changes yet.")
    diff = git("--no-pager", "diff", "--no-ext-diff", "HEAD", "--", "src")
    if diff.strip():
        print()
        print(diff.rstrip())


if __name__ == "__main__":
    main()
