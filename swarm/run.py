"""The swarm controller: `python -m swarm run | status | stop | init-zero | sync-tooling`.

Each line (`--line head-start` or `--line zero`) is grown on its own branch of the same
name, with its own home folder. `init-zero` creates the zero line's branch: the tooling
with an empty rulebook and no history.

The swarm stops at the first of:
  * the time budget (--hours, default 8),
  * a plateau: --plateau rejections in a row (default 25) with nothing merged,
  * the session budget (--max-sessions, default 400, all agents together),
  * `python -m swarm stop` (or the file <home>/state/STOP), or Ctrl-C.
Hitting the Claude usage limit pauses every agent (10, 20, 40, then 60 min)
instead of stopping; a pause that would outlast the time budget stops the run.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from swarm.agent import AgentWorker
from swarm.config import LINES, PYTHON, REPO, Settings, default_home, find_claude, line_profile
from swarm.gitops import branch_exists, git, rev
from swarm.judge import Judge, Submission

log = logging.getLogger("swarm")

HISTORY_COLUMNS = [
    "gen",
    "time",
    "commit",
    "agent",
    "lane",
    "summary",
    "ifs",
    "lines",
    "rule_modules",
    "sprt_elo",
    "sprt_lo",
    "sprt_hi",
    "puzzle_accuracy",
    "mate_in_2",
    "forks",
    "elo_vs_seed",
    "elo_vs_seed_lo",
    "elo_vs_seed_hi",
]
#: The zero line also records each generation against the head-start line's seed.
REFERENCE_COLUMNS = [
    "score_vs_reference",
    "elo_vs_reference",
    "elo_vs_reference_lo",
    "elo_vs_reference_hi",
]


def fmt_elo(v: dict) -> str:
    elo, ci = v.get("elo"), v.get("elo_95") or [None, None]
    if elo is None:
        return "n/a"
    lo = "-inf" if ci[0] is None else f"{ci[0]:+.0f}"
    hi = "+inf" if ci[1] is None else f"{ci[1]:+.0f}"
    return f"{elo:+.1f} [{lo}, {hi}]"


class Swarm:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.state = settings.state
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.started = time.time()
        self.deadline = self.started + settings.hours * 3600
        self.paused_until = 0.0
        self.pause_minutes = 10
        self.sessions = 0
        self.next_id = 1
        self.generation = 0
        self.merged = 0
        self.rejected = 0
        self.rejected_in_a_row = 0
        self.cost_usd = 0.0
        self.stop_reason = ""
        self.ledger: list[dict] = []
        self.agents: list[AgentWorker] = []
        self.judge: Judge | None = None

    # -- setup -------------------------------------------------------------------------

    def claim_pid(self) -> None:
        """Refuse to start if another swarm is already running from this home."""
        pid_file = self.state / "swarm.pid"
        if pid_file.exists():
            try:
                other = int(pid_file.read_text())
                os.kill(other, 0)
            except (ValueError, OSError):
                pass  # stale pid file: that process is gone
            else:
                if other != os.getpid():
                    raise SystemExit(
                        f"a swarm is already running from {self.settings.home} (pid {other}); "
                        "stop it with `python -m swarm stop` first"
                    )
        pid_file.write_text(f"{os.getpid()}\n")

    def setup(self) -> None:
        s = self.settings
        self.state.mkdir(parents=True, exist_ok=True)
        self.claim_pid()
        (self.state / "STOP").unlink(missing_ok=True)
        if not PYTHON.exists():
            raise SystemExit(f"{PYTHON} missing: run `make install` first")
        if not s.fake and not s.claude_bin:
            s.claude_bin = find_claude()
        if s.api_key and not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("--api-key needs ANTHROPIC_API_KEY set in the environment")
        line = s.integration
        if not branch_exists(line):
            if s.zero:
                raise SystemExit("no zero branch yet: run `python -m swarm init-zero` first")
            git("branch", line, "main")
            log.info("created %s from main", line)
        seed_file = self.state / "seed.txt"
        if not seed_file.exists():
            seed_file.write_text(rev(line) + "\n")
        seed = seed_file.read_text().strip()
        git("worktree", "prune")
        for name, ref in (("judge", line), ("base", line), ("seed", seed)):
            path = s.worktrees / name
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                git("worktree", "add", "--detach", str(path), ref)
        self.load_ledger()
        self.judge = Judge(self)
        roster = line_profile(s.line).TEAM
        if s.judge_only:
            team = roster  # nobody starts, but every agent can still get its verdicts
        elif s.team:
            lanes = dict(roster)
            unknown = [name for name in s.team if name not in lanes]
            if unknown:
                raise SystemExit(f"--team: not in the {s.line} roster: {', '.join(unknown)}")
            team = [(name, lanes[name]) for name in s.team]
        else:
            team = (
                roster[: s.agents]
                if s.agents <= len(roster)
                else [
                    (f"{name}-{i}", lane)
                    for i in range(s.agents // len(roster) + 1)
                    for name, lane in roster
                ][: s.agents]
            )
        for name, lane in team:
            agent = AgentWorker(self, name, lane)
            agent.setup()
            self.agents.append(agent)
        self.resume()
        self.requeue(s.requeue)
        if not (self.state / "history.csv").exists():
            start = "empty rulebook" if s.zero else "seed rulebook"
            log.info("benchmarking the %s (generation 0)", start)
            bench = self.judge.hidden_benchmark(s.worktrees / "seed")
            self.append_history(0, seed, "seed", "", start, {}, bench)
        self.backfill_history()

    def backfill_history(self) -> None:
        """Benchmark merges whose hidden benchmark a previous run stopped before finishing."""
        with open(self.state / "history.csv") as f:
            done = {int(row["gen"]) for row in csv.DictReader(f)}
        merged = [entry for entry in self.ledger if entry["accepted"]]
        for gen, entry in enumerate(merged, start=1):
            if gen in done or not entry.get("merged"):
                continue
            log.info("benchmarking generation %s (#%s), unfinished last run", gen, entry["id"])
            git("checkout", "-f", "--detach", entry["merged"], cwd=self.judge.J)
            bench = self.judge.hidden_benchmark(self.judge.J)
            self.append_history(
                gen, entry["merged"], entry["agent"], entry["lane"], entry["summary"], entry, bench
            )

    def resume(self) -> None:
        """Carry over what a previous run left: session counts, cost and queued submissions."""
        for agent in self.agents:
            path = agent.dir / "sessions.jsonl"
            if not path.exists():
                continue
            records = [json.loads(line) for line in path.read_text().splitlines() if line]
            agent.session = max((r.get("session", 0) for r in records), default=0)
            self.sessions += len(records)
            self.cost_usd += sum(r.get("cost_usd") or 0.0 for r in records)
        judged = {entry["id"] for entry in self.ledger}
        by_name = {agent.agent: agent for agent in self.agents}
        for path in sorted(self.pending_dir.glob("*.json"), key=lambda p: int(p.stem)):
            sub = Submission(**json.loads(path.read_text()))
            agent = by_name.get(sub.agent)
            if agent is None or sub.id in judged:
                path.unlink()
                continue
            agent.pending = sub
            self.next_id = max(self.next_id, sub.id + 1)
            self.judge.queue.put(sub)
            log.info("re-queued #%s by %s: %s", sub.id, sub.agent, sub.summary[:80])

    def requeue(self, ids: tuple[int, ...]) -> None:
        """Judge past verdicts again (say, with a more patient SPRT), under fresh ids."""
        by_id = {entry["id"]: entry for entry in self.ledger}
        by_name = {agent.agent: agent for agent in self.agents}
        for old in ids:
            entry = by_id.get(old)
            if entry is None:
                raise SystemExit(f"--requeue {old}: no verdict with that id in the ledger")
            agent = by_name.get(entry["agent"])
            if agent is None:
                raise SystemExit(f"--requeue {old}: {entry['agent']} is not in this run's team")
            summary = f"{entry['summary']} (judged again: #{old})"
            self.submit(agent, summary, entry["commit"], base="")

    @property
    def pending_dir(self) -> Path:
        path = self.state / "pending"
        path.mkdir(exist_ok=True)
        return path

    def load_ledger(self) -> None:
        path = self.state / "ledger.jsonl"
        if path.exists():
            self.ledger = [json.loads(line) for line in path.read_text().splitlines() if line]
        for entry in self.ledger:
            self.next_id = max(self.next_id, entry["id"] + 1)
            if entry["accepted"]:
                self.merged += 1
            else:
                self.rejected += 1
        self.generation = self.merged
        if self.ledger:
            log.info("resuming: %s merged, %s rejected", self.merged, self.rejected)

    # -- called by agents and the judge ---------------------------------------------------

    def claim_session(self) -> bool:
        with self.lock:
            if self.sessions >= self.settings.max_sessions:
                return False
            self.sessions += 1
            return True

    def record_session(self, agent: str, record: dict) -> None:
        with self.lock:
            self.cost_usd += record.get("cost_usd") or 0.0
        if record.get("denied"):
            log.warning("%s was denied tools: %s", agent, record["denied"])
        log.info(
            "%s session %s: %ss, %s turns, %s",
            agent,
            record["session"],
            record["seconds"],
            record["turns"],
            "error " + str(record["subtype"])
            if record["is_error"]
            else record["result"][:100].replace("\n", " "),
        )

    def hit_usage_limit(self, agent: str, text: str) -> None:
        with self.lock:
            if self.paused_until > time.time():
                return
            self.paused_until = time.time() + self.pause_minutes * 60
            log.warning(
                "usage limit hit (%s: %s); pausing all agents %s min",
                agent,
                text,
                self.pause_minutes,
            )
            self.pause_minutes = min(self.pause_minutes * 2, 60)
        if self.paused_until > self.deadline:
            self.stop("usage limit would outlast the time budget")

    def submit(self, agent: AgentWorker, summary: str, commit: str, base: str) -> Submission:
        with self.lock:
            sub = Submission(
                self.next_id, agent.agent, agent.lane, summary, commit, base, agent.session
            )
            self.next_id += 1
        log.info("#%s submitted by %s: %s", sub.id, agent.agent, summary)
        (self.pending_dir / f"{sub.id}.json").write_text(json.dumps(dataclasses.asdict(sub)))
        self.judge.queue.put(sub)
        return sub

    def record_verdict(self, sub: Submission, verdict: dict) -> None:
        entry = {
            "id": sub.id,
            "agent": sub.agent,
            "lane": sub.lane,
            "summary": sub.summary,
            "commit": sub.commit,
            "session": sub.session,
            "submitted_at": sub.submitted_at,
            "decided_at": time.time(),
            **{k: v for k, v in verdict.items() if k not in ("losses", "details")},
        }
        with self.lock:
            self.ledger.append(entry)
            with open(self.state / "ledger.jsonl", "a") as f:
                f.write(json.dumps(entry) + "\n")
            (self.pending_dir / f"{sub.id}.json").unlink(missing_ok=True)
            if verdict["accepted"]:
                self.merged += 1
                self.generation += 1
                self.rejected_in_a_row = 0
                self.pause_minutes = max(10, self.pause_minutes)
            else:
                self.rejected += 1
                self.rejected_in_a_row += 1
        word = "MERGED" if verdict["accepted"] else f"rejected at {verdict['gate']}"
        log.info(
            "#%s %s (%s): %s %s",
            sub.id,
            word,
            sub.agent,
            verdict["reason"],
            fmt_elo(verdict) if "elo" in verdict else "",
        )
        agent = next(a for a in self.agents if a.agent == sub.agent)
        agent.deliver(self.inbox_text(sub, verdict))

    def record_generation(self, sub: Submission, verdict: dict, bench: dict) -> None:
        self.append_history(
            self.generation, verdict["merged"], sub.agent, sub.lane, sub.summary, verdict, bench
        )
        vs = bench.get("vs_seed") or {}
        log.info(
            "generation %s: %s ifs, puzzles %s%%, vs seed %s",
            self.generation,
            bench["ifs"],
            (bench.get("puzzles") or {}).get("accuracy"),
            fmt_elo(vs),
        )
        if "vs_reference" in bench:
            log.info(
                "generation %s vs the head-start line's seed: score %s, %s",
                self.generation,
                bench["vs_reference"].get("score"),
                fmt_elo(bench["vs_reference"]),
            )

    def append_history(self, gen, commit, agent, lane, summary, verdict, bench) -> None:
        path = self.state / "history.csv"
        themes = (bench.get("puzzles") or {}).get("by_theme", {})
        vs = bench.get("vs_seed") or {"elo": 0.0, "elo_95": [0.0, 0.0]}
        ci = verdict.get("elo_95") or [None, None]
        row = {
            "gen": gen,
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "commit": commit[:10],
            "agent": agent,
            "lane": lane,
            "summary": summary,
            "ifs": bench["ifs"],
            "lines": bench["lines"],
            "rule_modules": bench["rule_modules"],
            "sprt_elo": verdict.get("elo"),
            "sprt_lo": ci[0],
            "sprt_hi": ci[1],
            "puzzle_accuracy": (bench.get("puzzles") or {}).get("accuracy"),
            "mate_in_2": themes.get("mateIn2", {}).get("accuracy"),
            "forks": themes.get("fork", {}).get("accuracy"),
            "elo_vs_seed": vs.get("elo"),
            "elo_vs_seed_lo": (vs.get("elo_95") or [None])[0],
            "elo_vs_seed_hi": (vs.get("elo_95") or [None, None])[1],
        }
        columns = HISTORY_COLUMNS
        if self.settings.zero:
            columns = HISTORY_COLUMNS + REFERENCE_COLUMNS
            ref = bench.get("vs_reference") or {}
            ref_ci = ref.get("elo_95") or [None, None]
            row.update(
                score_vs_reference=ref.get("score"),
                elo_vs_reference=ref.get("elo"),
                elo_vs_reference_lo=ref_ci[0],
                elo_vs_reference_hi=ref_ci[1],
            )
        new = not path.exists()
        with open(path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            if new:
                writer.writeheader()
            writer.writerow(row)

    # -- what agents read -------------------------------------------------------------------

    def elapsed_text(self) -> str:
        minutes = int((time.time() - self.started) // 60)
        left = max(0, int((self.deadline - time.time()) // 60))
        return f"{minutes // 60}h{minutes % 60:02d}m (about {left // 60}h{left % 60:02d}m left)"

    def scoreboard(self, n: int = 15) -> str:
        with self.lock:
            recent = self.ledger[-n:]
        lines = []
        for e in recent:
            if e["accepted"]:
                outcome = f"MERGED, {fmt_elo(e)} Elo"
            elif e.get("elo") is not None:
                outcome = f"rejected ({e['reason']}, {fmt_elo(e)} Elo)"
            else:
                outcome = f"rejected at {e['gate']} ({e['reason']})"
            lines.append(f"- #{e['id']} {e['agent']}: {e['summary']} -> {outcome}")
        text = "Recent verdicts, oldest first:\n" + "\n".join(lines) if lines else ""
        waiting = []
        for path in sorted(self.pending_dir.glob("*.json"), key=lambda p: int(p.stem)):
            try:
                sub = json.loads(path.read_text())
            except (OSError, ValueError):
                continue  # judged and removed while we were reading
            waiting.append(f"- #{sub['id']} {sub['agent']}: {sub['summary']}")
        if waiting:
            text += (
                "\n\nWaiting for the judge (not judged yet: don't submit the same idea):\n"
                + "\n".join(waiting)
            )
        return text.strip()

    def inbox_text(self, sub: Submission, verdict: dict) -> str:
        word = "ACCEPTED (merged)" if verdict["accepted"] else "REJECTED"
        parts = [
            f"# Verdict on your submission #{sub.id} (session {sub.session}): {word}",
            f"Change: {sub.summary}",
            f"Gate: {verdict['gate']}: {verdict['reason']}",
        ]
        if "elo" in verdict:
            parts.append(
                f"Match: {fmt_elo(verdict)} Elo over {verdict['games']} games "
                f"(W/D/L {verdict['wdl']}), LLR {verdict['llr']}, bounds {verdict['bounds']}, "
                f"rulebook now {verdict['ifs']} ifs ({verdict['ifs_delta']:+d})."
            )
        if verdict.get("details"):
            parts.append("Details:\n```\n" + verdict["details"][-2000:] + "\n```")
        if verdict.get("losses"):
            parts.append(
                "## Games your version lost (each move's comment is the rule that chose it)"
            )
            parts += [f"```\n{g}\n```" for g in verdict["losses"]]
        with self.lock:
            mine = [e for e in self.ledger if e["agent"] == sub.agent]
        if mine:
            parts.append("## All your verdicts")
            for e in mine:
                result = "MERGED " + fmt_elo(e) if e["accepted"] else f"rejected ({e['reason']})"
                parts.append(f"- #{e['id']}: {e['summary']} -> {result}")
        return "\n\n".join(parts) + "\n"

    # -- lifecycle ----------------------------------------------------------------------------

    def stop(self, reason: str) -> None:
        if not self.stop_event.is_set():
            self.stop_reason = reason
            log.warning("stopping: %s", reason)
            self.stop_event.set()

    def status(self) -> dict:
        return {
            "running": not self.stop_event.is_set(),
            "updated": time.time(),
            "started": self.started,
            "deadline": self.deadline,
            "elapsed": self.elapsed_text(),
            "generation": self.generation,
            "merged": self.merged,
            "rejected": self.rejected,
            "rejected_in_a_row": self.rejected_in_a_row,
            "plateau": self.settings.plateau,
            "sessions": self.sessions,
            "max_sessions": self.settings.max_sessions,
            "api_equivalent_cost_usd": round(self.cost_usd, 2),
            "paused_until": self.paused_until if self.paused_until > time.time() else None,
            "queue": self.judge.queue.qsize() if self.judge else 0,
            "judge": (
                f"#{self.judge.current.id} ({self.judge.current.agent}): {self.judge.stage}"
                if self.judge and self.judge.current
                else (self.judge.stage if self.judge else "")
            ),
            "agents": {
                a.agent: {"lane": a.lane, "session": a.session, "state": a.state}
                for a in self.agents
            },
            "stop_reason": self.stop_reason,
            "model": self.settings.model,
            "effort": self.settings.effort,
        }

    def write_status(self) -> None:
        tmp = self.state / "status.json.tmp"
        tmp.write_text(json.dumps(self.status(), indent=2))
        tmp.replace(self.state / "status.json")

    def run(self) -> None:
        self.setup()
        self.judge.start()
        for agent in [] if self.settings.judge_only else self.agents:
            agent.start()
            time.sleep(3)  # stagger the first sessions
        s = self.settings
        if s.judge_only:
            log.info(
                "judging the queue only (%s submissions), no agents; SPRT [%s, %s], up to %s pairs",
                self.judge.queue.qsize(),
                s.elo0,
                s.elo1,
                s.sprt_pairs,
            )
        log.info(
            "swarm running: %s agents (%s, effort %s), %s h budget, plateau %s, billed to %s",
            0 if s.judge_only else len(self.agents),
            self.settings.model,
            self.settings.effort,
            self.settings.hours,
            self.settings.plateau,
            "ANTHROPIC_API_KEY" if self.settings.api_key else "the claude login",
        )
        while not self.stop_event.is_set():
            self.write_status()
            if (self.state / "STOP").exists():
                self.stop("stop requested")
            elif time.time() > self.deadline:
                self.stop(f"time budget of {self.settings.hours} h used")
            elif self.rejected_in_a_row >= self.settings.plateau:
                self.stop(f"plateau: {self.rejected_in_a_row} rejections in a row")
            elif (
                all(not a.is_alive() for a in self.agents)
                and self.judge.queue.empty()
                and self.judge.current is None
                and self.judge.stage == "idle"  # not still benchmarking a merge
            ):
                self.stop(
                    "the queue is judged"
                    if self.settings.judge_only
                    else "all agents finished (session budget used)"
                )
            self.stop_event.wait(5)
        for agent in self.agents:
            agent.kill()
        for agent in self.agents:
            agent.join(30)
        self.judge.join(30)
        self.write_status()
        (self.state / "swarm.pid").unlink(missing_ok=True)
        log.info(
            "stopped (%s): %s merged, %s rejected, %s sessions, ~$%.2f API-equivalent",
            self.stop_reason,
            self.merged,
            self.rejected,
            self.sessions,
            self.cost_usd,
        )


# -- CLI ------------------------------------------------------------------------------------------


def print_status(home: Path) -> None:
    state = home / "state"
    path = state / "status.json"
    if not path.exists():
        print("no swarm has run here yet")
        return
    st = json.loads(path.read_text())
    stale = time.time() - st["updated"] > 60
    running = st["running"] and not stale
    print(
        f"swarm: {'RUNNING' if running else 'STOPPED'}"
        + (f" ({st['stop_reason']})" if st["stop_reason"] else "")
        + (" (status file is stale: the process is gone)" if st["running"] and stale else "")
    )
    print(f"  {st['elapsed']}  model {st['model']} effort {st['effort']}")
    print(
        f"  generation {st['generation']}: {st['merged']} merged, {st['rejected']} rejected "
        f"({st['rejected_in_a_row']}/{st['plateau']} in a row), sessions "
        f"{st['sessions']}/{st['max_sessions']}, ~${st['api_equivalent_cost_usd']} API-equivalent"
    )
    if st.get("paused_until"):
        until = time.strftime("%H:%M", time.localtime(st["paused_until"]))
        print(f"  PAUSED (usage limit) until {until}")
    print(f"  judge: {st['judge'] or 'idle'}   queue: {st['queue']}")
    for name, a in st["agents"].items():
        print(f"  {name:<14} {a['lane']:<11} session {a['session']:<3} {a['state']}")
    history = state / "history.csv"
    if history.exists():
        rows = list(csv.DictReader(history.open()))
        ref = "score_vs_reference" in (rows[0] if rows else {})
        print(
            "\n  gen  ifs  puzzles  elo vs seed"
            + ("  vs head-start seed" if ref else "")
            + "  change"
        )
        for r in rows[-10:]:
            vs = r["elo_vs_seed"] or "0"
            score = r.get("score_vs_reference") or ""
            extra = (
                f"  {float(score):>17.0%}" if ref and score else ("  " + " " * 17 if ref else "")
            )
            print(
                f"  {r['gen']:>3}  {r['ifs']:>3}  {r['puzzle_accuracy']:>6}%  "
                f"{float(vs):+11.1f}{extra}  {r['summary'][:60]}"
            )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(
        prog="python -m swarm",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(dest="command", required=True)
    defaults = Settings()
    run = sub.add_parser("run", help="start (or resume) the swarm")
    run.add_argument("--agents", type=int, default=defaults.agents)
    run.add_argument(
        "--team",
        type=lambda v: tuple(n.strip() for n in v.split(",") if n.strip()),
        default=(),
        help="agents by name from the line's roster, e.g. arbiter,endgames-a (instead of --agents)",
    )
    run.add_argument(
        "--judge-only", action="store_true", help="judge the queued submissions, start no agents"
    )
    run.add_argument(
        "--requeue",
        type=lambda v: tuple(int(n) for n in v.split(",") if n.strip()),
        default=(),
        help="judge these past verdicts again (ledger ids), e.g. with a more patient --elo1",
    )
    run.add_argument("--model", default=defaults.model)
    run.add_argument("--effort", default=defaults.effort)
    run.add_argument("--hours", type=float, default=defaults.hours)
    run.add_argument("--plateau", type=int, default=defaults.plateau)
    run.add_argument("--max-sessions", type=int, default=defaults.max_sessions)
    run.add_argument("--sprt-pairs", type=int, default=defaults.sprt_pairs)
    run.add_argument("--seed-pairs", type=int, default=defaults.seed_pairs)
    run.add_argument("--concurrency", type=int, default=defaults.concurrency)
    run.add_argument("--elo0", type=float, default=defaults.elo0)
    run.add_argument("--elo1", type=float, default=defaults.elo1)
    run.add_argument("--idle-cooldown", type=int, default=defaults.idle_cooldown)
    run.add_argument("--claude-bin", default="")
    run.add_argument("--fake", action="store_true", help="scripted agents, for testing")
    run.add_argument(
        "--api-key",
        action="store_true",
        help="bill agents to ANTHROPIC_API_KEY (needed for unattended runs); without it the "
        "key is removed from their environment and they use the claude login",
    )
    run.add_argument(
        "--detach",
        action="store_true",
        help="run in the background, so closing the terminal or editor doesn't stop it",
    )
    for name in ("run", "status", "stop"):
        target = run if name == "run" else sub.add_parser(name)
        target.add_argument("--line", choices=LINES, default="head-start")
        target.add_argument("--home", type=Path, help="default: the line's own home")
    init = sub.add_parser("init-zero", help="create the zero line's branch: no rules, no history")
    init.add_argument("--force", action="store_true", help="start the zero branch over")
    sync = sub.add_parser("sync-tooling", help="copy main's tooling (not its rules) onto a line")
    sync.add_argument("--line", choices=LINES, default="zero")
    args = p.parse_args(argv)

    if args.command in ("init-zero", "sync-tooling"):
        from swarm import lines

        if args.command == "init-zero":
            lines.init_zero(force=args.force)
        else:
            lines.sync_tooling(args.line)
        return
    if args.home is None:
        args.home = default_home(args.line)
    if args.command == "status":
        print_status(args.home)
        return
    if args.command == "stop":
        (args.home / "state").mkdir(parents=True, exist_ok=True)
        (args.home / "state" / "STOP").write_text("stop\n")
        print("asked the swarm to stop; it finishes within a few seconds")
        return

    if args.detach:
        state = args.home / "state"
        state.mkdir(parents=True, exist_ok=True)
        rest = [a for a in (sys.argv[1:] if argv is None else argv) if a != "--detach"]
        with open(state / "run.out", "a") as out:
            proc = subprocess.Popen(
                [sys.executable, "-m", "swarm", *rest],
                cwd=REPO,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        print(
            f"swarm started in the background (pid {proc.pid})\n"
            f"  progress: python -m swarm status --line {args.line}\n"
            f"  log:      {state / 'run.log'}\n"
            f"  stop:     python -m swarm stop --line {args.line}"
        )
        return

    settings = Settings(
        line=args.line,
        home=args.home,
        agents=args.agents,
        team=args.team,
        judge_only=args.judge_only,
        requeue=args.requeue,
        model=args.model,
        effort=args.effort,
        hours=args.hours,
        plateau=args.plateau,
        max_sessions=args.max_sessions,
        sprt_pairs=args.sprt_pairs,
        seed_pairs=args.seed_pairs,
        concurrency=args.concurrency,
        elo0=args.elo0,
        elo1=args.elo1,
        idle_cooldown=args.idle_cooldown,
        claude_bin=args.claude_bin,
        fake=args.fake,
        api_key=args.api_key,
    )
    settings.state.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(settings.state / "run.log"),
        ],
    )
    swarm = Swarm(settings)
    signal.signal(signal.SIGINT, lambda *_: swarm.stop("interrupted"))
    signal.signal(signal.SIGTERM, lambda *_: swarm.stop("terminated"))
    swarm.run()


if __name__ == "__main__":
    main()
