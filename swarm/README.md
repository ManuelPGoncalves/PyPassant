# The swarm

A team of Claude agents (default: 10 × Claude Haiku 5.5 at `xhigh` effort) that grows
PyPassant's rulebook, one judged change at a time.

```bash
.venv/bin/python -m swarm run       # start (or resume); defaults below
.venv/bin/python -m swarm run --detach   # same, in the background: survives closing the terminal or editor
.venv/bin/python -m swarm status    # what every agent and the judge are doing
.venv/bin/python -m swarm stop      # stop within a few seconds
```

**Lines.** A line is one attempt, with its own branch and its own home:

| Line | Starts from | Branch | Home |
|---|---|---|---|
| `head-start` (default) | the 52-if seed rulebook Claude wrote before the swarm (in a fork without a `head-start` branch: `main`'s rulebook) | `head-start` | `../pypassant-swarm/` |
| `zero` | an empty rulebook: a random mover | `zero` (no shared history) | `../pypassant-swarm-zero/` |

Pick one with `--line` on `run`, `status` and `stop`. The swarm code always runs from
this checkout; candidates, and the tests the judge runs, come from the line's branch.
`python -m swarm init-zero` creates the `zero` branch from `main` without the rulebook,
the docs or the results, and with no shared history. `main` ships one line's rulebook
(today the zero line's), so no line ever merges `main`: that would bring the other line's
rules. `python -m swarm sync-tooling --line <line>` copies `main`'s tooling onto a line
and keeps the line's own rulebook (between runs only). On the zero line
agents get fewer tools (no shell reads and no git; `swarm/tools/changes.py` shows their
own changes), are denied reads of the other line's folders, and every session's transcript is kept in
`state/agents/<name>/transcripts/`. `python swarm/tools/audit.py` lists any path a
session touched outside its worktree. Each zero-line merge also plays the head-start
seed, a live "has it passed the hand-written rulebook yet?" signal.

**How it works.** Every agent has a lane (tactics, defense, endgames, positional, the
arbiter, or steward), its own git worktree and a notes file that is its only memory.
Each session is a fresh headless `claude -p` run that starts from the current
line's branch, makes one change to `src/pypassant/modules/` or `src/pypassant/knowledge/`,
and ends with `SUBMIT:` or `NO SUBMISSION:`. Submissions queue for the **judge**, the only
way onto that branch. It checks, cheapest first: merge cleanly, only rulebook files,
tests, speed, a legality smoke match, then an SPRT match against the current rulebook
(H0 +0 / H1 +20 Elo, up to 1,500 game pairs). Lower `--elo1` once gains get small: a
tighter bound catches smaller improvements but needs more games per verdict. An agent
waits, spending nothing, until its verdict, including games it lost, lands in its inbox.
No peer votes: PyBot's report found a strict measurable gate beat voting and hierarchy.

After every merge the judge runs a **hidden benchmark** the agents never see:
5,000 Lichess puzzles and a fixed 400-game match against the line's first rulebook. That is
the data behind the README's plots (`<home>/state/history.csv`).

**Picking the team, and judging again.** `--agents N` takes the first N agents of the
line's roster (`TEAM` in `swarm/lanes_*.py`); `--team arbiter,endgames-a` picks them by
name instead. `--judge-only` judges what is queued and starts no agents.
`--requeue 159,164` sends past verdicts from the ledger back to the judge under fresh
ids. Together, with a lower `--elo1`, they re-test near misses that a quick SPRT gave up
on, at no token cost.

**When it stops.** At the first of: 8 hours (`--hours`), 25 rejections in a row
(`--plateau`), 400 sessions in total (`--max-sessions`), or `swarm stop` / Ctrl-C.
Only one swarm runs per home: a second `swarm run` refuses to start while the first is alive.
A swarm run in the foreground stops when its terminal closes; use `--detach` for long runs.
Hitting the Claude usage limit pauses every agent (10, 20, 40, then 60 minutes)
rather than stopping.

**Where things live.** Outside the repo, in the line's home (`--home`):
`worktrees/` (agents, judge, base, seed), `state/` (`run.log`, `ledger.jsonl` with every
verdict, `history.csv`, `status.json`, and `agents/<name>/` with NOTES, INBOX and
session logs). Merges land on the line's branch; agents work on local
`agents/<line>/<name>` branches. Which line's rulebook `main` ships is a human decision:
copy the line's `src/pypassant/modules/` and `src/pypassant/knowledge/` onto `main`.

**Auth and cost.** By default, agents run on whatever the `claude` CLI is logged in
with, and the orchestrator removes `ANTHROPIC_API_KEY` from their environment so a
stray key never bills a subscription run. That suits a supervised run on your own
Claude plan. For unattended runs, or if you have no Claude plan, use an API key:
`ANTHROPIC_API_KEY=... python -m swarm run --api-key`. Anthropic's consumer terms
restrict automated use of subscriptions. `status` reports the API-equivalent cost of
the sessions so far: about $0.08 per session at Haiku 5.5 prices in our first run.

**Honest limits.** The sandbox is soft. Agents are limited to a list of allowed tools
and can't see the benchmark files, but they could still run arbitrary Python. The
real protection is the judge, which runs outside their reach and decides on games
it plays itself.
