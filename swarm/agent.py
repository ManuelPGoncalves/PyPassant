"""One swarm agent: a loop of fresh headless Claude Code sessions in its own worktree.

Each session starts from the tip of its line's branch, edits the rulebook, and ends
with `SUBMIT: ...` or `NO SUBMISSION: ...`. A submission is committed and queued
for the judge; the agent then sleeps (spending nothing) until its verdict arrives.
"""

from __future__ import annotations

import json
import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from swarm import prompts
from swarm.config import ALLOWED_PATHS, REPO, default_home, line_profile
from swarm.gitops import git, rev
from swarm.judge import Submission
from swarm.tools.audit import audit_transcript

log = logging.getLogger("swarm.agent")

ALLOWED_TOOLS = [
    "Read",
    "Edit",
    "Write",
    "Glob",
    "Grep",
    "Bash(make test)",
    "Bash(make test:*)",
    "Bash(.venv/bin/python:*)",
    "Bash(.venv/bin/pypassant:*)",
    "Bash(.venv/bin/pytest:*)",
    "Bash(git status:*)",
    "Bash(git diff:*)",
    "Bash(ls:*)",
    "Bash(cat:*)",
    "Bash(head:*)",
    "Bash(wc:*)",
]
DISALLOWED_TOOLS = ["WebFetch", "WebSearch", "Agent", "Bash(git show:*)", "Bash(git log:*)"]

# The zero line starts from an empty rulebook, and the head-start line's rules sit in the
# same repo and on the same disk. Its agents get no free-form shell (no cat, ls, python -c
# or pytest) and no git at all: Claude Code approves read-only git commands by itself, and
# `git diff head-start` reads the seed's rules from the shared object store (an isolation
# probe showed it). swarm/tools/changes.py shows an agent its own changes instead. They
# may not read or write the main checkout, the head-start swarm or the backups.
ZERO_ALLOWED_TOOLS = [
    "Read",
    "Edit",
    "Write",
    "Glob",
    "Grep",
    "Bash(make test)",
    "Bash(make test:*)",
    "Bash(.venv/bin/python swarm/tools/practice.py)",
    "Bash(.venv/bin/python swarm/tools/practice.py:*)",
    "Bash(.venv/bin/python swarm/tools/quickmatch.py)",
    "Bash(.venv/bin/python swarm/tools/quickmatch.py:*)",
    "Bash(.venv/bin/pypassant explain:*)",
    "Bash(.venv/bin/python swarm/tools/changes.py)",
]
ZERO_DISALLOWED_TOOLS = ["Bash(git:*)"]


def off_limits() -> list[Path]:
    """What zero-line agents may not read: the main checkout, the head-start swarm and the
    backups. The checkout's .venv stays readable (each worktree's .venv links to it, and it
    holds only libraries, such as python-chess's source). Claude Code checks a path after
    resolving links, so `.venv/../src` still lands in a denied folder."""
    checkout = [p for p in sorted(REPO.iterdir()) if p.name != ".venv"]
    return [*checkout, default_home("head-start"), REPO.parent / "pypassant-backup-*"]


def tools_for(settings) -> tuple[list[str], list[str]]:
    """The allowed and disallowed tools for an agent of this line."""
    if not settings.zero:
        return ALLOWED_TOOLS, DISALLOWED_TOOLS
    denied = [
        f"{tool}(/{path}{tail})"
        for path in off_limits()
        for tail in ("", "/**")
        for tool in ("Read", "Edit", "Write")
    ]
    return ZERO_ALLOWED_TOOLS, DISALLOWED_TOOLS + ZERO_DISALLOWED_TOOLS + denied


MODEL_NAMES = {
    "claude-haiku-5-5": "Claude Haiku 5.5",
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "claude-opus-5-5": "Claude Opus 5.5",
}

# Environment variables of *this* Claude Code session that must not leak into the agents'.
SESSION_VARS = re.compile(
    r"^(CLAUDECODE|CLAUDE_CODE_.*|CLAUDE_PID|CLAUDE_EFFORT|CLAUDE_AGENT_SDK_VERSION|ANTHROPIC_API_KEY)$"
)
LIMIT_WORDS = re.compile(r"rate.?limit|usage limit|limit reached|overloaded|429|quota", re.I)


class AgentWorker(threading.Thread):
    def __init__(self, swarm, name: str, lane: str) -> None:
        super().__init__(name=name, daemon=True)
        self.swarm = swarm
        self.settings = swarm.settings
        self.agent = name
        self.lane = lane
        self.wt = self.settings.worktrees / "agents" / name
        self.dir = self.settings.state / "agents" / name
        self.notes = self.dir / "NOTES.md"
        self.inbox = self.dir / "INBOX.md"
        self.branch = self.settings.agent_branch(name)
        self.session = 0
        self.pending: Submission | None = None
        self.verdict_ready = threading.Event()
        self.state = "starting"
        self.failures = 0
        self.proc: subprocess.Popen | None = None

    # -- setup -------------------------------------------------------------------------

    def setup(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        if not self.notes.exists():
            self.notes.write_text(f"# Notes of {self.agent} ({self.lane})\n\n(nothing yet)\n")
        if not self.wt.exists():
            self.wt.parent.mkdir(parents=True, exist_ok=True)
            git(
                "worktree",
                "add",
                "--no-checkout",
                "--detach",
                str(self.wt),
                self.settings.integration,
            )
            git(
                "sparse-checkout",
                "set",
                "--no-cone",
                "/*",
                "!/bench/puzzles/lichess_sample.csv",
                "!/bench/results/",
                cwd=self.wt,
            )
        git("checkout", "-f", "-B", self.branch, self.settings.integration, cwd=self.wt)
        venv = self.wt / ".venv"
        if not venv.exists():
            venv.symlink_to(REPO / ".venv")

    def reset_to_main(self) -> str:
        git("checkout", "-f", "-B", self.branch, self.settings.integration, cwd=self.wt)
        git("clean", "-fd", "-q", cwd=self.wt)
        return rev("HEAD", cwd=self.wt)

    # -- loop --------------------------------------------------------------------------

    def sleep(self, seconds: float) -> None:
        self.swarm.stop_event.wait(seconds)

    def run(self) -> None:
        try:
            self.setup()
        except Exception:
            log.exception("%s: setup failed", self.agent)
            self.state = "broken"
            return
        while not self.swarm.stop_event.is_set():
            if self.pending is not None:
                self.state = f"waiting for verdict on #{self.pending.id}"
                if self.verdict_ready.wait(5):
                    self.verdict_ready.clear()
                    self.pending = None
                continue
            pause = self.swarm.paused_until - time.time()
            if pause > 0:
                self.state = f"paused ({int(pause // 60)} min left: usage limit)"
                self.sleep(min(pause, 30))
                continue
            if not self.swarm.claim_session():
                self.state = "done (session budget used)"
                return
            self.session += 1
            try:
                self.one_session()
            except Exception:
                log.exception("%s: session %s failed", self.agent, self.session)
                self.failures += 1
                self.sleep(min(60 * 2**self.failures, 1800))
        self.state = "stopped"

    def one_session(self) -> None:
        base = self.reset_to_main()
        self.state = f"session {self.session} running"
        started = time.time()
        result = self.run_claude(base)
        record = {
            "session": self.session,
            "started": started,
            "seconds": round(time.time() - started),
            "is_error": result.get("is_error"),
            "subtype": result.get("subtype"),
            "cost_usd": result.get("total_cost_usd"),
            "turns": result.get("num_turns"),
            "api_error_status": result.get("api_error_status"),
            "denied": [
                (d.get("tool_name"), str(d.get("tool_input", ""))[:120])
                for d in (result.get("permission_denials") or [])
            ][:10],
            "result": (result.get("result") or "")[:400],
        }
        transcript = self.transcript_path()
        outside = audit_transcript(transcript, self.wt, [self.dir])
        if outside:
            record["outside"] = outside[:20]
            log.warning(
                "%s session %s reached outside its folders: %s",
                self.agent,
                self.session,
                "; ".join(outside[:5]),
            )
        with open(self.dir / "sessions.jsonl", "a") as f:
            f.write(json.dumps(record) + "\n")
        self.swarm.record_session(self.agent, record)

        text = result.get("result") or ""
        if result.get("is_error") or result.get("subtype") not in (None, "success"):
            if result.get("api_error_status") == 429 or LIMIT_WORDS.search(text):
                self.swarm.hit_usage_limit(self.agent, text[:200])
            else:
                self.failures += 1
                self.state = "backing off after an error"
                self.sleep(min(60 * 2**self.failures, 1800))
            self.reset_to_main()
            return
        self.failures = 0

        summary = None
        for line in text.splitlines():
            m = re.match(r"\s*\**\s*SUBMIT:\s*(.+)", line)
            if m:
                summary = m.group(1).strip().strip("*`").strip()
                break
        # Agents can't delete files, so an emptied rulebook file means "remove this".
        for path in self.wt.glob("src/pypassant/*/*.py"):
            if path.name != "__init__.py" and not path.read_text().strip():
                path.unlink()
        changed = git("status", "--porcelain", "--", *ALLOWED_PATHS, cwd=self.wt)
        if summary and changed:
            git("add", "-A", "--", *ALLOWED_PATHS, cwd=self.wt)
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": f"pypassant swarm: {self.agent}",
                "GIT_AUTHOR_EMAIL": f"{self.agent}@swarm.pypassant.invalid",
                "GIT_COMMITTER_NAME": "pypassant swarm",
                "GIT_COMMITTER_EMAIL": "swarm@pypassant.invalid",
            }
            subprocess.run(
                [
                    "git",
                    "commit",
                    "-q",
                    "-m",
                    f"{summary}\n\nlane: {self.lane}, session {self.session}\n\n"
                    f"Co-Authored-By: {MODEL_NAMES.get(self.settings.model, self.settings.model)} "
                    "<noreply@anthropic.com>",
                ],
                cwd=self.wt,
                env=env,
                check=True,
                capture_output=True,
            )
            commit = rev("HEAD", cwd=self.wt)
            self.reset_untracked()
            self.pending = self.swarm.submit(self, summary, commit, base)
            self.state = f"submitted #{self.pending.id}"
            return
        self.reset_to_main()
        self.state = "cooling down (no submission)"
        self.sleep(self.settings.idle_cooldown)

    def reset_untracked(self) -> None:
        git("checkout", "-f", "--", ".", cwd=self.wt)
        git("clean", "-fd", "-q", cwd=self.wt)

    # -- the Claude session ------------------------------------------------------------------

    def run_claude(self, base: str) -> dict:
        system = prompts.system_prompt(
            self.agent,
            self.lane,
            len(self.swarm.agents),
            str(self.notes),
            str(self.inbox),
            self.settings,
        )
        prompt = prompts.session_prompt(
            session=self.session,
            name=self.agent,
            lane=self.lane,
            lane_brief=line_profile(self.settings.line).LANES[self.lane],
            gen=self.swarm.generation,
            merged=self.swarm.merged,
            rejected=self.swarm.rejected,
            elapsed=self.swarm.elapsed_text(),
            scoreboard=self.swarm.scoreboard(),
            inbox=self.inbox.read_text() if self.inbox.exists() else "",
        )
        env = {k: v for k, v in os.environ.items() if not SESSION_VARS.match(k)}
        if self.settings.api_key:  # opted in: agents bill this key, not the claude login
            env["ANTHROPIC_API_KEY"] = os.environ["ANTHROPIC_API_KEY"]
        env.update(
            {
                "PYTHONPATH": str(self.wt / "src"),
                "SWARM_BASE": base,
                "SWARM_AGENT": self.agent,
            }
        )
        allowed, disallowed = tools_for(self.settings)
        if self.settings.fake:
            cmd = [sys.executable, str(REPO / "swarm" / "tools" / "fake_agent.py")]
        else:
            cmd = [
                self.settings.claude_bin,
                "-p",
                prompt,
                "--model",
                self.settings.model,
                "--effort",
                self.settings.effort,
                "--output-format",
                "stream-json",
                "--verbose",
                "--permission-mode",
                "dontAsk",
                "--permission-prompts",
                "none",
                "--no-session-persistence",
                "--append-system-prompt",
                system,
                "--add-dir",
                str(self.dir),
                "--allowedTools",
                *allowed,
                "--disallowedTools",
                *disallowed,
            ]
        out_path = self.transcript_path()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        err_path = self.dir / "last_session.err"
        with open(out_path, "w") as out, open(err_path, "w") as err:
            self.proc = subprocess.Popen(
                cmd,
                cwd=self.wt,
                env=env,
                stdout=out,
                stderr=err,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
            start = time.time()
            while self.proc.poll() is None:
                if (
                    self.swarm.stop_event.is_set()
                    or time.time() - start > self.settings.session_timeout
                ):
                    self.kill()
                    break
                time.sleep(1)
        self.proc = None
        result = self.final_result(out_path)
        if result is not None:
            (self.dir / "last_session.json").write_text(json.dumps(result))
            return result
        tail = err_path.read_text()[-500:] if err_path.exists() else ""
        timed_out = time.time() - start > self.settings.session_timeout
        return {
            "is_error": True,
            "subtype": "timeout" if timed_out else "crash",
            "result": tail,
        }

    def transcript_path(self) -> Path:
        return self.dir / "transcripts" / f"session-{self.session:03d}.jsonl"

    @staticmethod
    def final_result(transcript: Path) -> dict | None:
        """The session's `result` event: the last line of a stream-json transcript."""
        try:
            lines = transcript.read_text().splitlines()
        except OSError:
            return None
        for line in reversed(lines):
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                return event
        return None

    def kill(self) -> None:
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(15)
        except (subprocess.TimeoutExpired, ProcessLookupError):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def deliver(self, verdict_text: str) -> None:
        self.inbox.write_text(verdict_text)
        self.verdict_ready.set()
