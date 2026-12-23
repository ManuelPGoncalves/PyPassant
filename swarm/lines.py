"""Branches for the swarm's lines: create the zero line, and copy tooling onto a line.

Everything is built with git plumbing in a temporary index, so the main checkout and its
uncommitted work are never touched.

* `init_zero`: the zero branch's root commit. main's tooling (runtime, referee, swarm,
  tests) with an empty rulebook, and nothing that describes the head-start line's rules:
  no docs, no results, no seeded lane notes, a README of its own. No history.
* `sync_tooling`: a commit on a line that brings in main's tooling and keeps the line's own
  rulebook. A merge can't do this for the zero line: it would bring the seed's rules.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from swarm.config import ALLOWED_PATHS, REPO
from swarm.gitops import branch_exists, git, rev

RULEBOOK_DIRS = tuple(p.rstrip("/") for p in ALLOWED_PATHS)
#: Never on the zero line: they describe or contain the head-start line's rules.
ZERO_EXCLUDED = (
    "docs",
    "bench/results",
    "swarm/lanes_seeded.py",
    "tests/test_tactics.py",  # every test in it is about the seed rules
    "README.md",
)
ZERO_FLAG = ".zero-line"
ZERO_README = """\
# PyPassant: the zero line

This branch is PyPassant's from-zero experiment. Its rulebook (`src/pypassant/modules/`)
started empty, and every rule in it was written by a swarm of AI agents. With no rules,
the engine plays a random legal move.

The runtime, the referee and the swarm are the same as on `main`, which has the full
project and its README.
"""


def _index_env(index: Path) -> dict:
    return {**os.environ, "GIT_INDEX_FILE": str(index)}


def _blob(text: str) -> str:
    proc = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        input=text,
        text=True,
        capture_output=True,
        check=True,
        cwd=REPO,
    )
    return proc.stdout.strip()


def _build_tree(*, zero: bool, rulebook_from: str | None) -> str:
    """main's tree, minus the rulebook (and, for zero, minus ZERO_EXCLUDED), plus the
    rulebook of `rulebook_from` (or an empty one).

    main ships one line's rulebook, and may carry that line's ZERO_FLAG with it, so the
    flag is never taken from main: a line gets it only if it is the zero line."""
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        env = _index_env(index)
        git("read-tree", "main", env=env)
        drop = [*RULEBOOK_DIRS, ZERO_FLAG, *(ZERO_EXCLUDED if zero else ())]
        git("rm", "--cached", "-r", "-q", "--ignore-unmatch", "--", *drop, env=env)
        if rulebook_from is None:
            entries = [
                line
                for line in git("ls-tree", "-r", "main", "--", *RULEBOOK_DIRS).splitlines()
                if line.endswith("/__init__.py")
            ]
        else:
            entries = git("ls-tree", "-r", rulebook_from, "--", *RULEBOOK_DIRS).splitlines()
        for entry in entries:
            meta, path = entry.split("\t", 1)
            mode, _, sha = meta.split()
            git("update-index", "--add", "--cacheinfo", f"{mode},{sha},{path}", env=env)
        if zero:
            for path, text in (
                (ZERO_FLAG, "zero line: the rulebook started empty\n"),
                ("README.md", ZERO_README),
            ):
                git("update-index", "--add", "--cacheinfo", f"100644,{_blob(text)},{path}", env=env)
        return git("write-tree", env=env)


def _seed_names() -> list[str]:
    """Names of the head-start line's rule modules that are distinctive enough to grep for.
    (Before the head-start branch existed, main held the seed's rulebook.)"""
    names = []
    source = "head-start" if branch_exists("head-start") else "main"
    for line in git("ls-tree", "-r", "--name-only", source, "--", *RULEBOOK_DIRS).splitlines():
        stem = Path(line).stem
        if stem != "__init__":
            names.append(Path(line).name if "_" not in stem.strip("_") else stem)
    return sorted(set(names))


def init_zero(force: bool = False) -> None:
    if branch_exists("zero") and not force:
        raise SystemExit("the zero branch already exists (pass --force to start it over)")
    tree = _build_tree(zero=True, rulebook_from=None)
    commit = git(
        "commit-tree",
        tree,
        "-m",
        "The zero line starts: the tooling, an empty rulebook\n\n"
        "With no rules the engine plays a random legal move. Every rule after this commit "
        "is written by the swarm.",
    )
    git("update-ref", "refs/heads/zero", commit)
    rules = git("ls-tree", "-r", "--name-only", commit, "--", *RULEBOOK_DIRS).splitlines()
    print(f"zero: root commit {commit[:10]}, rulebook files: {', '.join(rules) or '(none)'}")
    names = _seed_names()
    hits = git("grep", "-n", "-I", "-F", *[f"-e{n}" for n in names], commit, "--", ".", check=False)
    if hits:
        print(f"\nmentions of the head-start line's rule names, to review ({len(names)} names):")
        for hit in hits.splitlines()[:60]:
            print("  " + hit.split(":", 1)[-1][:150])
    else:
        print("no mentions of the head-start line's rule names")


def sync_tooling(line: str) -> None:
    if not branch_exists(line):
        raise SystemExit(f"no {line} branch")
    tip = rev(line)
    zero = git("ls-tree", "--name-only", tip, "--", ZERO_FLAG) == ZERO_FLAG
    tree = _build_tree(zero=zero, rulebook_from=tip)
    if tree == git("rev-parse", f"{tip}^{{tree}}"):
        print(f"{line} already has main's tooling")
        return
    commit = git(
        "commit-tree",
        tree,
        "-p",
        tip,
        "-m",
        f"Bring {line} up to date with main's tooling\n\nThe rulebook is unchanged.",
    )
    git("update-ref", f"refs/heads/{line}", commit, tip)
    print(f"{line}: {tip[:10]} -> {commit[:10]} (main's tooling, the line's own rulebook)")
