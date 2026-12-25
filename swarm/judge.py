"""The judge: the only path into a line's branch (head-start or zero).

Gates, cheapest first: merge cleanly -> touch only the rulebook -> tests ->
speed -> legality smoke match -> SPRT against the current rulebook. On a pass it
moves the line's branch forward, then runs the hidden benchmark (puzzles the agents
never see, plus a fixed match against the line's first rulebook, and on the zero
line one against the head-start seed) for the plots.
"""

from __future__ import annotations

import io
import json
import logging
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import chess.pgn

from swarm.config import ALLOWED_PATHS, HIDDEN_PUZZLES, MODEL_NAMES, PYTHON, REPO
from swarm.gitops import git, rev

sys.path.insert(0, str(REPO / "bench"))
import ifcount  # noqa: E402

log = logging.getLogger("swarm.judge")

JUDGE_ENV = {
    "GIT_AUTHOR_NAME": "pypassant judge",
    "GIT_AUTHOR_EMAIL": "judge@pypassant.invalid",
    "GIT_COMMITTER_NAME": "pypassant judge",
    "GIT_COMMITTER_EMAIL": "judge@pypassant.invalid",
}

SPEED_CHECK = """
import json, random, sys, time
import chess
from pypassant.runtime.engine import Engine
engine = Engine()
rng = random.Random(99)
times = []
while len(times) < 150:
    board = chess.Board()
    for _ in range(rng.randint(0, 100)):
        moves = list(board.legal_moves)
        if not moves:
            break
        board.push(rng.choice(moves))
    if board.is_game_over():
        continue
    start = time.perf_counter()
    engine.choose(board)
    times.append(time.perf_counter() - start)
print(json.dumps({"mean": sum(times) / len(times), "max": max(times)}))
"""


@dataclass
class Submission:
    id: int
    agent: str
    lane: str
    summary: str
    commit: str
    base: str
    session: int
    submitted_at: float = field(default_factory=time.time)


class Stopped(Exception):
    pass


class Judge(threading.Thread):
    def __init__(self, swarm) -> None:
        super().__init__(name="judge", daemon=True)
        self.swarm = swarm
        self.settings = swarm.settings
        self.queue: queue.Queue[Submission] = queue.Queue()
        self.current: Submission | None = None
        self.stage = "idle"
        wt = self.settings.worktrees
        self.J, self.B, self.S = wt / "judge", wt / "base", wt / "seed"
        self.tmp = self.settings.state / "judge"
        self.tmp.mkdir(parents=True, exist_ok=True)

    # -- process helper ------------------------------------------------------------

    def _run(self, cmd: list[str], *, cwd: Path, env_src: Path | None, timeout: float):
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        if env_src is not None:
            env["PYTHONPATH"] = str(env_src / "src")
        out_path = self.tmp / "proc.out"
        with open(out_path, "w") as out:
            proc = subprocess.Popen(
                cmd,
                cwd=cwd,
                env=env,
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            start = time.time()
            while proc.poll() is None:
                if self.swarm.stop_event.is_set() or time.time() - start > timeout:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(10)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                    if self.swarm.stop_event.is_set():
                        raise Stopped()
                    return 124, out_path.read_text()[-4000:]
                time.sleep(0.5)
        return proc.returncode, out_path.read_text()[-4000:]

    def _referee(self, args: list[str], *, timeout: float = 3600) -> dict:
        out = self.tmp / "match.json"
        out.unlink(missing_ok=True)
        code, text = self._run(
            [
                str(PYTHON),
                str(REPO / "bench" / "referee.py"),
                *args,
                "--quiet",
                "--json",
                str(out),
                "--concurrency",
                str(self.settings.concurrency),
            ],
            cwd=REPO,
            env_src=None,
            timeout=timeout,
        )
        if code != 0 or not out.exists():
            raise RuntimeError(f"referee failed ({code}): {text[-1500:]}")
        return json.loads(out.read_text())

    # -- main loop -------------------------------------------------------------------

    def run(self) -> None:
        while not self.swarm.stop_event.is_set():
            try:
                sub = self.queue.get(timeout=2)
            except queue.Empty:
                continue
            self.current = sub
            try:
                verdict = self.evaluate(sub)
            except Stopped:
                return
            except Exception as exc:  # a judge bug must not kill the swarm
                log.exception("judge error on #%s", sub.id)
                verdict = {"accepted": False, "gate": "judge", "reason": f"judge error: {exc}"}
            self.current, self.stage = None, "idle"
            self.swarm.record_verdict(sub, verdict)
            if verdict.get("accepted"):
                try:
                    self.stage = "hidden benchmark"
                    self.swarm.record_generation(sub, verdict, self.hidden_benchmark(self.J))
                except Stopped:
                    return
                except Exception:
                    log.exception("hidden benchmark failed")
                self.stage = "idle"

    def reject(self, gate: str, reason: str, **extra) -> dict:
        return {"accepted": False, "gate": gate, "reason": reason, **extra}

    def evaluate(self, sub: Submission) -> dict:
        J, B = self.J, self.B
        tip = rev(self.settings.integration)
        started = time.time()

        self.stage = "merge"
        git("checkout", "-f", "--detach", tip, cwd=J)
        git("clean", "-fdx", "-q", cwd=J)
        git("checkout", "-f", "--detach", tip, cwd=B)
        # Credit the model that wrote the change, as the agent's own commit names it (a
        # judge-only run re-judges work by other models than its own setting).
        coauthor = git(
            "log", "-1", "--format=%(trailers:key=Co-Authored-By,valueonly)", sub.commit
        ).splitlines()
        model = MODEL_NAMES.get(self.settings.model, self.settings.model)
        message = (
            f"swarm: {sub.summary} ({sub.agent})\n\n"
            f"Co-Authored-By: {coauthor[0] if coauthor else f'{model} <noreply@anthropic.com>'}"
        )
        env = {**os.environ, **JUDGE_ENV}
        merged = subprocess.run(
            ["git", "merge", "--no-ff", "--no-edit", "-m", message, sub.commit],
            cwd=J,
            capture_output=True,
            text=True,
            env=env,
        )
        if merged.returncode != 0:
            git("merge", "--abort", cwd=J, check=False)
            return self.reject(
                "merge", "conflicts with the current rulebook; rebuild it on the new main"
            )

        changed = [f for f in git("diff", "--name-only", tip, "HEAD", cwd=J).splitlines() if f]
        if not changed:
            return self.reject("diff", "no changes")
        outside = [f for f in changed if not f.startswith(ALLOWED_PATHS)]
        if outside:
            return self.reject("paths", f"changes files outside the rulebook: {', '.join(outside)}")

        self.stage = "tests"
        code, text = self._run(
            [str(PYTHON), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
            cwd=J,
            env_src=J,
            timeout=900,
        )
        if code != 0:
            return self.reject("tests", "tests failed", details=text[-2500:])

        self.stage = "speed"
        code, text = self._run([str(PYTHON), "-c", SPEED_CHECK], cwd=J, env_src=J, timeout=600)
        if code != 0:
            return self.reject("speed", "speed check crashed", details=text[-1500:])
        speed = json.loads(text.strip().splitlines()[-1])
        if speed["mean"] > 0.1 or speed["max"] > 1.0:
            return self.reject(
                "speed",
                f"too slow: mean {speed['mean'] * 1000:.0f} ms, max {speed['max'] * 1000:.0f} ms "
                "per move (limits: 100 ms mean, 1000 ms max)",
            )

        self.stage = "smoke"
        smoke = self._referee([f"pypassant@{J}", "random", "--pairs", "15", "--seed", str(sub.id)])
        # A young zero-line rulebook can't be asked to crush a random mover: there the
        # smoke test only checks that every move is legal and in time.
        too_weak = not self.settings.zero and (smoke["stats"]["score"] or 0) < 0.9
        if smoke["forfeits"] or too_weak:
            return self.reject(
                "smoke",
                f"legality smoke test failed vs random: {smoke['wdl']}, "
                f"forfeits {smoke['forfeits']}",
            )

        size_new = ifcount.count(J / "src" / "pypassant" / "modules")
        size_old = ifcount.count(B / "src" / "pypassant" / "modules")
        steward = sub.lane == "steward"
        if steward and not (
            size_new["ifs"] < size_old["ifs"] or size_new["lines"] < size_old["lines"]
        ):
            return self.reject("size", "steward changes must shrink the rulebook (ifs or lines)")

        self.stage = "sprt"
        elo0 = self.settings.steward_elo0 if steward else self.settings.elo0
        elo1 = self.settings.steward_elo1 if steward else self.settings.elo1
        pgn = self.tmp / f"sprt-{sub.id}.pgn"
        match = self._referee(
            [
                f"pypassant@{J}",
                f"pypassant@{B}",
                "--sprt",
                "--pairs",
                str(self.settings.sprt_pairs),
                "--min-pairs",
                "50",
                "--elo0",
                str(elo0),
                "--elo1",
                str(elo1),
                "--seed",
                str(1000 + sub.id),
                "--pgn",
                str(pgn),
            ]
        )
        s = match["stats"]
        result = {
            "elo": s["elo"],
            "elo_95": s["elo_95"],
            "llr": s["llr"],
            "games": s["games"],
            "sprt": s["sprt"],
            "bounds": [elo0, elo1],
            "wdl": match["wdl"],
            "seconds": round(time.time() - started),
            "ifs": size_new["ifs"],
            "ifs_delta": size_new["ifs"] - size_old["ifs"],
            "losses": self.lost_games(pgn, f"pypassant@{J}"),
        }
        if not s["sprt"].startswith("H1"):
            why = "not stronger" if s["sprt"].startswith("H0") else "inconclusive at the game cap"
            return self.reject("sprt", f"SPRT {why}", **result)

        new_tip = rev("HEAD", cwd=J)
        git("update-ref", f"refs/heads/{self.settings.integration}", new_tip, tip)
        git("checkout", "-f", "--detach", new_tip, cwd=B)
        return {
            "accepted": True,
            "gate": "sprt",
            "reason": "SPRT passed",
            "merged": new_tip,
            **result,
        }

    def lost_games(self, pgn_path: Path, candidate: str, limit: int = 2) -> list[str]:
        if not pgn_path.exists():
            return []
        lost = []
        stream = io.StringIO(pgn_path.read_text())
        while len(lost) < limit and (game := chess.pgn.read_game(stream)) is not None:
            h = game.headers
            if (h["White"] == candidate and h["Result"] == "0-1") or (
                h["Black"] == candidate and h["Result"] == "1-0"
            ):
                color = "white" if h["White"] == candidate else "black"
                body = str(game).split("\n\n", 1)[-1]
                lost.append(f"(you played {color}; {h.get('Termination', '')})\n{body[:2500]}")
        pgn_path.unlink(missing_ok=True)
        return lost

    # -- hidden benchmark ----------------------------------------------------------------

    def hidden_benchmark(self, tree: Path) -> dict:
        size = ifcount.count(tree / "src" / "pypassant" / "modules")
        out = self.tmp / "puzzles.json"
        code, text = self._run(
            [
                str(PYTHON),
                str(REPO / "bench" / "puzzles" / "run_puzzles.py"),
                "--file",
                str(HIDDEN_PUZZLES),
                "--json",
                str(out),
            ],
            cwd=tree,
            env_src=tree,
            timeout=1800,
        )
        puzzles = json.loads(out.read_text()) if code == 0 else {}
        bench = {
            "ifs": size["ifs"],
            "lines": size["lines"],
            "rule_modules": size["rule_modules"],
            "puzzles": puzzles,
        }
        if tree != self.S:
            match = self._referee(
                [
                    f"pypassant@{tree}",
                    f"pypassant@{self.S}",
                    "--pairs",
                    str(self.settings.seed_pairs),
                    "--seed",
                    "777",
                ]
            )
            bench["vs_seed"] = match["stats"]
        reference = self.settings.reference
        if reference is not None:
            match = self._referee(
                [
                    f"pypassant@{tree}",
                    f"pypassant@{reference}",
                    "--pairs",
                    str(self.settings.seed_pairs),
                    "--seed",
                    "778",
                ]
            )
            bench["vs_reference"] = match["stats"]
        return bench
