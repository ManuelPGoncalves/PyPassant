"""One swarm agent: a loop of fresh headless Claude Code sessions in its own worktree.

Each session starts from the current swarm/main, edits the rulebook, and ends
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

from swarm import prompts
from swarm.config import ALLOWED_PATHS, INTEGRATION, REPO
from swarm.gitops import git, rev
from swarm.judge import Submission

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
        self.branch = f"swarm/agent/{name}"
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
            git("worktree", "add", "--no-checkout", "--detach", str(self.wt), INTEGRATION)
            git(
                "sparse-checkout",
                "set",
                "--no-cone",
                "/*",
                "!/bench/puzzles/lichess_sample.csv",
                "!/bench/results/",
                cwd=self.wt,
            )
        git("checkout", "-f", "-B", self.branch, INTEGRATION, cwd=self.wt)
        venv = self.wt / ".venv"
        if not venv.exists():
            venv.symlink_to(REPO / ".venv")

    def reset_to_main(self) -> str:
        git("checkout", "-f", "-B", self.branch, INTEGRATION, cwd=self.wt)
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
                    "Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>",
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
                "json",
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
                *ALLOWED_TOOLS,
                "--disallowedTools",
                *DISALLOWED_TOOLS,
            ]
        out_path = self.dir / "last_session.json"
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
        try:
            return json.loads(out_path.read_text())
        except (json.JSONDecodeError, OSError):
            tail = err_path.read_text()[-500:] if err_path.exists() else ""
            timed_out = time.time() - start > self.settings.session_timeout
            return {
                "is_error": True,
                "subtype": "timeout" if timed_out else "crash",
                "result": tail,
            }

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
