#!/usr/bin/env python3
"""Which files did the agents touch outside their own worktree and notes?

Every agent session is saved as a stream-json transcript. This lists each tool call whose
file path (Read, Edit, Write, Glob, Grep, or a path in a Bash command) falls outside the
agent's worktree and its state folder. On the zero line that is how we show the swarm
never looked at the head-start line's rules.

    python swarm/tools/audit.py --line zero          # every session of every agent
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path

PATH_KEYS = ("file_path", "path", "notebook_path")
# Rule code that reaches for these could read the other line at run time, which no
# permission rule can stop, so a written .py file that mentions one is flagged.
CODE_MARKERS = re.compile(
    r"pypassant-swarm(?!-zero)|pypassant-backup|head-start|/Users/|~/|\.\./"
    r"|\bsubprocess\b|\bos\.system\b|\bgit\b"
)


def _paths(name: str, args: dict) -> list[str]:
    found = [str(args[k]) for k in PATH_KEYS if isinstance(args.get(k), str) and args[k]]
    pattern = args.get("pattern")
    if (
        name == "Glob"
        and isinstance(pattern, str)
        and (pattern.startswith(("/", "~")) or ".." in pattern)
    ):
        found.append(pattern)
    if name == "Bash" and isinstance(args.get("command"), str):
        try:
            words = shlex.split(args["command"])
        except ValueError:
            words = args["command"].split()
        for word in words:
            for part in word.split("="):  # --file=/x and similar
                if part.startswith(("/", "~")) or "../" in part or part == "..":
                    found.append(part)
    return found


def _inside(path: str, cwd: Path, roots: list[Path]) -> bool:
    p = Path(os.path.expanduser(path))
    if not p.is_absolute():
        p = cwd / p
    p = Path(os.path.normpath(p))
    return any(p == r or r in p.parents for r in roots) or _claude_own(p, cwd)


def _claude_own(p: Path, worktree: Path) -> bool:
    """Claude Code keeps a session's background-command output (in its temp folder) and
    saved tool results (in ~/.claude/projects) in folders named after the working
    directory: the agent's own output, not the other line's."""
    slug = re.sub(r"[^A-Za-z0-9-]", "-", str(worktree))
    if re.match(rf"(/private)?/tmp/claude-\d+/{re.escape(slug)}(/|$)", str(p)):
        return True
    projects = Path.home() / ".claude" / "projects" / slug
    return p == projects or projects in p.parents


REFUSED = " (refused)"


def audit_transcript(transcript: Path, worktree: Path, allowed: list[Path]) -> list[str]:
    """Tool calls in one session transcript that reach outside `worktree` and `allowed`,
    or could reach the other line. Calls the harness refused end in REFUSED; any other
    hit went through and needs a look."""
    roots = [Path(os.path.normpath(r)) for r in (worktree, *allowed)]
    try:
        events = [json.loads(line) for line in transcript.read_text().splitlines() if line]
    except (OSError, json.JSONDecodeError):
        return []
    refused = {
        block.get("tool_use_id")
        for event in events
        if event.get("type") == "user"
        for block in (event.get("message") or {}).get("content") or []
        if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error")
    }
    outside = []
    for event in events:
        if event.get("type") != "assistant":
            continue
        for block in (event.get("message") or {}).get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name, args = block.get("name", ""), block.get("input") or {}
            hits = [
                f"{name}: {path}"
                for path in _paths(name, args)
                if not _inside(path, worktree, roots)
            ] + _suspicious(name, args)
            suffix = REFUSED if block.get("id") in refused else ""
            outside += [hit + suffix for hit in hits]
    return outside


def _suspicious(name: str, args: dict) -> list[str]:
    """Attempts that stay inside the worktree but could still reach the other line: any
    git command (the repository is shared), and rule code that names another folder."""
    hits = []
    command = args.get("command")
    if name == "Bash" and isinstance(command, str) and re.search(r"(^|[\s;&|/])git\b", command):
        hits.append(f"Bash: git command: {command[:120]}")
    path = str(args.get("file_path") or "")
    if name in ("Write", "Edit", "MultiEdit") and path.endswith(".py"):
        text = " ".join(str(args.get(k) or "") for k in ("content", "new_string")) + " ".join(
            str(e.get("new_string", "")) for e in args.get("edits") or []
        )
        for m in sorted({m.group(0) for m in CODE_MARKERS.finditer(text)}):
            hits.append(f"{name}: {path} mentions {m!r}")
    return hits


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from swarm.config import LINES, default_home

    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--line", choices=LINES, default="zero")
    p.add_argument("--home", type=Path)
    args = p.parse_args(argv)
    home = args.home or default_home(args.line)
    agents = sorted((home / "state" / "agents").glob("*/"))
    total = through = sessions = 0
    for agent_dir in agents:
        worktree = home / "worktrees" / "agents" / agent_dir.name
        for transcript in sorted((agent_dir / "transcripts").glob("session-*.jsonl")):
            sessions += 1
            for hit in audit_transcript(transcript, worktree, [agent_dir]):
                total += 1
                through += not hit.endswith(REFUSED)
                print(f"{agent_dir.name} {transcript.stem}: {hit}")
    print(
        f"{sessions} sessions audited: {total} attempts to reach outside the agents' own "
        f"folders, {total - through} refused, {through} went through"
    )
    return 1 if through else 0


if __name__ == "__main__":
    sys.exit(main())
