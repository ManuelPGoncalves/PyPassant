"""Charts for the README, about the zero line: the rulebook the swarm grew from nothing.

    python bench/plot.py              # reads bench/results (and the live swarm state if present)
    python bench/plot.py --out DIR

* climb: score against a random mover, Maia 1100 and Stockfish 1320 over hours of swarm
  time (bench/results/ratings-zero.json, made by bench/rate_generations.py --line zero).
* scorecard: the latest generation against every rated opponent
  (bench/results/calibration-zero-genN.json, made by bench/calibrate.py).
* lanes: merged and rejected submissions per lane (the swarm's ledger).

When the zero line's state folder exists, its history and ledger, and the start and end of
each run (from its run.log), are first copied into bench/results/swarm-zero, so the
published charts can be redrawn from the repo alone. Each chart is written twice, as
NAME-light.svg and NAME-dark.svg; the README shows the one that matches the reader's theme
with a <picture> element. Needs matplotlib: `pip install -e ".[plots]"`.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
LIVE_STATE = REPO.parent / "pypassant-swarm-zero" / "state"
RESULTS = REPO / "bench" / "results"
SNAPSHOT = RESULTS / "swarm-zero"

THEMES = {
    "light": {
        "surface": "#ffffff",
        "text": "#191919",
        "muted": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "blue": "#257de0",
        "orange": "#f47230",
        "aqua": "#00b894",
        "before": "#a6a6a6",
    },
    "dark": {
        "surface": "#191919",
        "text": "#efefef",
        "muted": "#9c9c9c",
        "grid": "#303030",
        "axis": "#474747",
        "blue": "#338ced",
        "orange": "#e76624",
        "aqua": "#00a888",
        "before": "#6e6e6e",
    },
}

LANES = ["tactics", "defense", "endgames", "positional", "arbiter", "steward"]

WIDTH = 720  # px; SVG units are points at 72 dpi, so 1 pt = 1 px
LEFT, RIGHT = 64, 24


# -- data -----------------------------------------------------------------------------------------


def num(value: str | None) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def load_history(path: Path) -> list[dict]:
    with open(path) as f:
        return list(csv.DictReader(f))


RUN_START = re.compile(r"^(\d\d:\d\d:\d\d) swarm swarm running: (\d+) agents \(([\w.-]+)")
RUN_STOP = re.compile(r"^(\d\d:\d\d:\d\d) swarm stopped")


def parse_runs(log: str, first_day: datetime, anchors: list[datetime] = ()) -> list[dict]:
    """Each run's start and end, from the swarm's run.log. Its lines carry only a time of
    day, so the date moves on whenever the clock goes backwards (no run is a day long).
    That misses days with no runs at all, so `anchors`, moments known to fall inside some
    run (the agents' session start times), move a run and the ones after it to the
    first later date that has one."""
    runs, day, last = [], first_day.date(), None
    for line in log.splitlines():
        m = RUN_START.match(line) or RUN_STOP.match(line)
        stamp = re.match(r"^(\d\d:\d\d:\d\d) ", line)
        if not stamp:
            continue
        clock = datetime.strptime(stamp.group(1), "%H:%M:%S").time()
        if last is not None and clock < last:
            day += timedelta(days=1)
        last = clock
        when = datetime.combine(day, clock)
        if m and m.re is RUN_START:
            runs.append({"start": when, "agents": int(m.group(2)), "model": m.group(3)})
        elif m and runs and "stop" not in runs[-1]:
            runs[-1]["stop"] = when
    runs = [r for r in runs if "stop" in r]
    shift = timedelta(0)
    for r in runs:
        r["start"], r["stop"] = r["start"] + shift, r["stop"] + shift
        for days in range(15):
            d = timedelta(days=days)
            if any(r["start"] + d <= a <= r["stop"] + d for a in anchors):
                r["start"], r["stop"], shift = r["start"] + d, r["stop"] + d, shift + d
                break
    # A judge-only run (0 agents) re-judges old work: it is not swarm time.
    return [r for r in runs if r["agents"] > 0]


def save_runs(runs: list[dict], path: Path) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["start", "stop", "agents", "model"])
        for r in runs:
            w.writerow(
                [r["start"].isoformat(" "), r["stop"].isoformat(" "), r["agents"], r["model"]]
            )


def load_runs(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path) as f:
        return [
            {
                "start": datetime.fromisoformat(r["start"]),
                "stop": datetime.fromisoformat(r["stop"]),
                "agents": int(r["agents"]),
                "model": r["model"],
            }
            for r in csv.DictReader(f)
        ]


def swarm_hours(when: datetime, runs: list[dict]) -> float:
    """Hours of swarm time before `when`: the runs before it, and the part of its own run.
    A merge decided between runs counts at the end of the run before."""
    total = 0.0
    for r in runs:
        if when < r["start"]:
            break
        if when <= r["stop"]:
            return total + (when - r["start"]).total_seconds() / 3600
        total += (r["stop"] - r["start"]).total_seconds() / 3600
    return total


def load_ledger(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


# -- shared styling -------------------------------------------------------------------------------


def new_figure(t: dict, height: int):
    fig = plt.figure(figsize=(WIDTH / 72, height / 72), dpi=72)
    fig.patch.set_facecolor(t["surface"])
    return fig


def add_axes(fig, top_px: int, bottom_px: int, left_px: int = LEFT, right_px: int = RIGHT):
    w, h = fig.get_size_inches() * 72
    return fig.add_axes(
        (left_px / w, bottom_px / h, 1 - (left_px + right_px) / w, 1 - (top_px + bottom_px) / h)
    )


def heading(fig, t: dict, title: str, subtitle: str) -> None:
    h = fig.get_size_inches()[1] * 72
    fig.text(16 / WIDTH, 1 - 26 / h, title, color=t["text"], fontsize=15, fontweight="bold")
    fig.text(16 / WIDTH, 1 - 46 / h, subtitle, color=t["muted"], fontsize=11)


def style(ax, t: dict, grid: str = "y") -> None:
    ax.set_facecolor(t["surface"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(t["axis"])
    ax.spines["bottom"].set_linewidth(1)
    ax.tick_params(colors=t["muted"], labelsize=11, length=0, pad=6)
    ax.grid(axis=grid, color=t["grid"], linewidth=1, linestyle="-")
    ax.set_axisbelow(True)


def axis_label(ax, t: dict, x: str = "", y: str = "") -> None:
    if x:
        ax.set_xlabel(x, color=t["muted"], fontsize=11, labelpad=8)
    if y:
        ax.set_ylabel(y, color=t["muted"], fontsize=11, labelpad=8)


def dots(ax, t: dict, xs, ys, color: str, zorder: int = 4) -> None:
    """8px markers with a 2px ring in the surface colour, so overlapping points stay apart."""
    ax.plot(xs, ys, "o", ms=8, mfc=color, mec=t["surface"], mew=2, zorder=zorder, clip_on=False)


def hbar(ax, y: float, x0: float, x1: float, color: str, height_px: float = 20, rounded=True):
    """A horizontal bar whose data end has 4px rounded corners and whose baseline end is square."""
    if x1 <= x0:
        return
    inv = ax.transData.inverted()
    (ax0, ay0), (ax1, ay1) = inv.transform([(0, 0), (1, 1)])
    px_x, px_y = abs(ax1 - ax0), abs(ay1 - ay0)
    h = height_px * px_y
    radius = 4 * px_x
    if rounded and x1 - x0 > 2 * radius:
        ax.add_patch(
            FancyBboxPatch(
                (x0, y - h / 2),
                x1 - x0,
                h,
                boxstyle=f"round,pad=0,rounding_size={radius}",
                mutation_aspect=px_y / px_x,
                fc=color,
                ec="none",
            )
        )
        ax.add_patch(Rectangle((x0, y - h / 2), 2 * radius, h, fc=color, ec="none"))
    else:
        ax.add_patch(Rectangle((x0, y - h / 2), x1 - x0, h, fc=color, ec="none"))


def legend(fig, t: dict, items: list[tuple[str, str]], y_px: int) -> None:
    h = fig.get_size_inches()[1] * 72
    fig.legend(
        handles=[Patch(fc=color, ec="none", label=label) for label, color in items],
        loc="upper left",
        bbox_to_anchor=(16 / WIDTH, 1 - y_px / h),
        ncol=len(items),
        frameon=False,
        fontsize=11,
        labelcolor=t["text"],
        handlelength=1.0,
        handleheight=1.0,
        columnspacing=1.6,
        borderaxespad=0,
        borderpad=0,
    )


def save(fig, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, format="svg", facecolor=fig.get_facecolor(), metadata={"Date": None})
    plt.close(fig)


# -- charts ---------------------------------------------------------------------------------------


#: The climb's opponents: one anyone can picture, one human-like, one engine. In the
#: categorical palette's fixed order.
CLIMB_OPPONENTS = [
    ("random", "Random mover", "blue"),
    ("maia-1100", "Maia 1100", "orange"),
    ("stockfish-1320", "Stockfish 1320", "aqua"),
]
MODEL_NAMES = {
    "claude-haiku-5-5": "Haiku 5.5",
    "claude-sonnet-5-5": "Sonnet 5.5",
    "claude-opus-5-5": "Opus 5.5",
}


def hours_text(h: float) -> str:
    """7.55 -> "7½", 6.0 -> "6": whole or half hours, as people say them."""
    halves = round(h * 2)
    return f"{halves // 2}½" if halves % 2 else str(halves // 2)


def _spread(ends: list[float], gap: float) -> list[float]:
    """Label heights for line ends, nudged at least `gap` apart and kept in order."""
    order = sorted(range(len(ends)), key=lambda i: ends[i])
    out = list(ends)
    for k in range(1, len(order)):
        i, j = order[k - 1], order[k]
        out[j] = max(out[j], out[i] + gap)
    return out


def chart_climb(data: dict, t: dict, out: Path) -> None:
    """Score against three fixed opponents, generation by generation, over swarm time."""
    ratings, history, runs = data["ratings"], data["history"], data["runs"]
    gens = ratings.get("generations", [])
    if len(gens) < 2 or not runs:
        return
    when = {int(h["gen"]): datetime.fromisoformat(h["time"]) for h in history}
    xs = [swarm_hours(when[g["gen"]], runs) for g in gens]
    total = sum((r["stop"] - r["start"]).total_seconds() / 3600 for r in runs)
    last = gens[-1]

    fig = new_figure(t, 470)
    maia, stockfish = last["scores"].get("maia-1100"), last["scores"].get("stockfish-1320")

    def even(s: float | None) -> bool:
        return s is not None and 0.45 <= s <= 0.55  # within the noise of a 50% score

    if even(maia) and even(stockfish):
        reached = "even with Maia 1100 and Stockfish 1320"
    elif maia is not None and maia > 0.55 and even(stockfish):
        reached = "beating Maia 1100"
    else:
        reached = f"{maia:.0%} against Maia 1100"
    heading(
        fig,
        t,
        f"From a random mover to {reached} in {hours_text(total)} hours",
        f"Score (wins plus half the draws) of the rulebook as the swarm grew it, "
        f"{ratings['games_per_anchor']} games per opponent and point.",
    )
    ax = add_axes(fig, top_px=96, bottom_px=52, left_px=56, right_px=150)
    style(ax, t)
    xmax = max(total, round(total))  # the axis ends on a whole hour
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.axhline(0.5, color=t["muted"], lw=1, ls=(0, (4, 3)), zorder=1)

    # Which agents ran when: one label per stretch of runs with the same model.
    h = 0.0
    stretches = []
    for r in runs:
        length = (r["stop"] - r["start"]).total_seconds() / 3600
        name = MODEL_NAMES.get(r["model"], r["model"])
        if stretches and stretches[-1]["model"] == name:
            stretches[-1]["end"] = h + length
            stretches[-1]["agents"].add(r["agents"])
        else:
            stretches.append(
                {"model": name, "start": h, "end": h + length, "agents": {r["agents"]}}
            )
        h += length
    for k, st in enumerate(stretches):
        if k:
            ax.axvline(st["start"], color=t["axis"], lw=1, zorder=1)
        counts = sorted(st["agents"])
        n = str(counts[0]) if len(counts) == 1 else f"{counts[0]}-{counts[-1]}"
        ax.annotate(
            f"{n} {st['model']} agents",
            ((st["start"] + st["end"]) / 2, 1.0),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
            color=t["muted"],
            fontsize=10.5,
            annotation_clip=False,
        )

    ends = []
    for key, label, color in CLIMB_OPPONENTS:
        pts = [
            (x, g["scores"][key])
            for x, g in zip(xs, gens, strict=True)
            if g["scores"].get(key) is not None
        ]
        if not pts:
            continue
        px, py = zip(*pts, strict=True)
        ax.plot(
            px, py, color=t[color], lw=2, zorder=3, solid_capstyle="round", solid_joinstyle="round"
        )
        dots(ax, t, px, py, t[color])
        ends.append((py[-1], f"{label}  {py[-1]:.0%}"))
    heights = _spread([e for e, _ in ends], gap=0.075)
    for (_, text), y in zip(ends, heights, strict=True):
        ax.annotate(
            text,
            (xmax, y),
            xytext=(14, 0),
            textcoords="offset points",
            va="center",
            color=t["text"],
            fontsize=11,
            annotation_clip=False,
        )
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(1))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f} h"))
    axis_label(ax, t, x="hours of swarm time", y="score")
    save(fig, out)


SCORECARD_ORDER = [
    ("random", "Random mover"),
    ("greedy", "Greedy capturer"),
    ("maia-1100", "Maia 1100"),
    ("stockfish-1320", "Stockfish 1320"),
    ("maia-1300", "Maia 1300"),
    ("maia-1500", "Maia 1500"),
    ("stockfish-1500", "Stockfish 1500"),
    ("maia-1700", "Maia 1700"),
    ("maia-1900", "Maia 1900"),
    ("stockfish-1700", "Stockfish 1700"),
    ("stockfish-2000", "Stockfish 2000"),
]


def _scores(calibration: dict) -> dict[str, float]:
    return {
        m["anchor"]: m["stats"]["score"]
        for m in calibration.get("matches", [])
        if m.get("stats", {}).get("score") is not None
    }


def _verdicts(calibration: dict) -> dict[str, str]:
    """Per opponent: "beats" or "loses" when the 95% interval clears zero, else "even"."""
    out = {}
    for m in calibration.get("matches", []):
        stats = m.get("stats", {})
        lo, hi = stats.get("elo_95") or (None, None)
        if lo is not None and lo > 0:
            out[m["anchor"]] = "beats"
        elif hi is not None and hi < 0:
            out[m["anchor"]] = "loses"
        elif lo is not None and hi is not None:
            out[m["anchor"]] = "even"
        elif stats.get("score") is not None:  # near-perfect scores have an open-ended interval
            out[m["anchor"]] = "beats" if stats["score"] > 0.5 else "loses"
    return out


def _games(calibration: dict) -> int:
    counts = [m["stats"]["games"] for m in calibration.get("matches", []) if m.get("stats")]
    return max(counts) if counts else 0


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def chart_scorecard(calibrations: dict, t: dict, out: Path) -> None:
    """Score of the latest generation against each opponent, weakest first."""
    now = calibrations.get("now", {})
    after = _scores(now)
    rows = [(key, label) for key, label in SCORECARD_ORDER if key in after]
    if not rows:
        return
    row = 30
    fig = new_figure(t, 110 + row * len(rows))
    verdict = _verdicts(now)
    simple = {"random", "greedy"}  # the unrated bots, named as a group to keep the title short
    beaten = [label for k, label in rows if verdict.get(k) == "beats" and k not in simple]
    if not beaten and any(verdict.get(k) == "beats" for k in simple):
        beaten = ["the simple bots"]  # named only when nothing rated is beaten: the title is short
    even = [label for k, label in rows if verdict.get(k) == "even"]
    title = f"It beats {_join(beaten)}" if beaten else "Who it beats"
    if even:
        title += f" and is even with {_join(even)}"
    heading(
        fig,
        t,
        title,
        f"{calibrations['now_label'].capitalize()}: score (wins plus half the draws) over "
        f"{_games(now)} games each. Bold: a win beyond the margin of error.",
    )
    ax = add_axes(fig, top_px=70, bottom_px=36, left_px=128, right_px=64)
    style(ax, t, grid="x")
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(0, 1)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_yticks(range(len(rows)), [label for _, label in rows])
    ax.tick_params(axis="y", colors=t["text"])
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    for i, (key, _) in enumerate(rows):
        hbar(ax, i, 0, after[key], t["blue"], height_px=16)
        ax.annotate(
            f"{after[key]:.0%}",
            (1, i),
            xytext=(10, 0),
            textcoords="offset points",
            va="center",
            color=t["text"],
            fontsize=11,
            fontweight="bold" if verdict.get(key) == "beats" else "normal",
            annotation_clip=False,
        )
    ax.axvline(0.5, color=t["text"], lw=1, ls=(0, (4, 3)), zorder=5)
    save(fig, out)


def chart_lanes(ledger: list[dict], t: dict, out: Path) -> None:
    """Per lane: how many submissions were merged and how many were rejected."""
    # A change judged again (`swarm run --requeue`) is still one change: count it once.
    ledger = [e for e in ledger if "(judged again: #" not in e.get("summary", "")]
    merged = Counter(e["lane"] for e in ledger if e.get("accepted"))
    rejected = Counter(e["lane"] for e in ledger if not e.get("accepted"))
    lanes = [lane for lane in LANES if merged[lane] + rejected[lane]]
    lanes += sorted({e["lane"] for e in ledger} - set(lanes) - set(LANES))
    if not lanes:
        return
    row = 34
    fig = new_figure(t, 120 + row * len(lanes))
    total_m, total = sum(merged.values()), len(ledger)
    heading(
        fig,
        t,
        f"{total_m} of {total} submitted changes were merged",
        "Submissions by lane. A change merges only if it beats the current rulebook (SPRT).",
    )
    legend(fig, t, [("merged", t["blue"]), ("rejected", t["orange"])], y_px=60)
    ax = add_axes(fig, top_px=88, bottom_px=32, left_px=96, right_px=96)
    style(ax, t, grid="x")
    ax.spines["bottom"].set_visible(False)
    xmax = max(merged[lane] + rejected[lane] for lane in lanes)
    ax.set_xlim(0, xmax)
    ax.set_ylim(len(lanes) - 0.5, -0.5)
    ax.set_yticks(range(len(lanes)), lanes)
    ax.tick_params(axis="y", colors=t["text"])
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=6))
    (x0, _), (x1, _) = ax.transData.inverted().transform([(0, 0), (1, 0)])
    gap = 2 * abs(x1 - x0)  # 2px in data units
    for i, lane in enumerate(lanes):
        m, r = merged[lane], rejected[lane]
        if m:
            hbar(ax, i, 0, m - (gap / 2 if r else 0), t["blue"], rounded=not r)
        if r:
            hbar(ax, i, m + (gap / 2 if m else 0), m + r, t["orange"])
        ax.annotate(
            f"{m} / {m + r}",
            (m + r, i),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=t["muted"],
            fontsize=11,
            annotation_clip=False,
        )
    save(fig, out)


CHARTS = {
    "climb": ("all", chart_climb),
    "scorecard": ("calibrations", chart_scorecard),
    "lanes": ("ledger", chart_lanes),
}
OLD_CHARTS = ("hero", "progress", "gates")


def load_data(state: Path) -> dict:
    if state.exists():  # refresh the published copy of the swarm's records
        SNAPSHOT.mkdir(parents=True, exist_ok=True)
        for name in ("history.csv", "ledger.jsonl"):
            if (state / name).exists():
                shutil.copyfile(state / name, SNAPSHOT / name)
        log = state / "run.log"
        if log.exists() and (state / "history.csv").exists():
            first = datetime.fromisoformat(load_history(state / "history.csv")[0]["time"])
            anchors = [
                datetime.fromtimestamp(json.loads(line)["started"])
                for path in (state / "agents").glob("*/sessions.jsonl")
                for line in path.read_text().splitlines()
                if line.strip()
            ]
            save_runs(parse_runs(log.read_text(), first, anchors), SNAPSHOT / "runs.csv")
    ratings = RESULTS / "ratings-zero.json"
    # The newest full calibration of the zero line, bench/results/calibration-zero-genN.json.
    by_gen = {
        int(m.group(1)): f
        for f in RESULTS.glob("calibration-zero-gen*.json")
        if (m := re.fullmatch(r"calibration-zero-gen(\d+)\.json", f.name))
    }
    latest = max(by_gen) if by_gen else None
    history = SNAPSHOT / "history.csv"
    data = {
        "ratings": json.loads(ratings.read_text()) if ratings.exists() else {},
        "history": load_history(history) if history.exists() else [],
        "runs": load_runs(SNAPSHOT / "runs.csv"),
        "calibrations": {
            "now": json.loads(by_gen[latest].read_text()) if latest is not None else {},
            "now_label": f"generation {latest}",
        },
        "ledger": load_ledger(SNAPSHOT / "ledger.jsonl"),
    }
    data["all"] = data
    return data


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--state", type=Path, default=LIVE_STATE, help="the swarm's state folder")
    p.add_argument("--out", type=Path, default=REPO / "docs" / "img")
    args = p.parse_args(argv)
    plt.rcParams.update(
        {"svg.fonttype": "path", "font.family": "sans-serif", "svg.hashsalt": "pypassant"}
    )
    data = load_data(args.state)
    for name in OLD_CHARTS:
        for mode in THEMES:
            (args.out / f"{name}-{mode}.svg").unlink(missing_ok=True)
    for name, (source, draw) in CHARTS.items():
        for mode, theme in THEMES.items():
            out = args.out / f"{name}-{mode}.svg"
            before = out.stat().st_mtime_ns if out.exists() else None
            draw(data[source], theme, out)
            shown = out.relative_to(REPO) if out.is_relative_to(REPO) else out
            if out.exists() and out.stat().st_mtime_ns != before:
                print(f"wrote {shown}")
            else:
                print(f"skipped {shown}: not enough data")


if __name__ == "__main__":
    main()
