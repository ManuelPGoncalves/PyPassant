"""Charts for the README.

    python bench/plot.py              # reads bench/results (and the live swarm state if present)
    python bench/plot.py --out DIR

* climb: estimated rating of every generation (bench/results/ratings.json, made by
  bench/rate_generations.py).
* scorecard: the seed and the latest generation against each rated opponent
  (bench/results/calibration-*.json, made by bench/calibrate.py).
* lanes: merged and rejected submissions per lane (the swarm's ledger).

When the swarm's state folder exists, its history and ledger are first copied into
bench/results/swarm, so the published charts can be redrawn from the repo alone.
Each chart is written twice, as NAME-light.svg and NAME-dark.svg; the README shows
the one that matches the reader's theme with a <picture> element. Needs matplotlib:
`pip install -e ".[plots]"`.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
LIVE_STATE = REPO.parent / "pypassant-swarm" / "state"
RESULTS = REPO / "bench" / "results"

THEMES = {
    "light": {
        "surface": "#ffffff",
        "text": "#191919",
        "muted": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "blue": "#257de0",
        "orange": "#f47230",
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


def rule_name(entry: dict) -> str:
    """The rule a merge added or changed, for labels: `some_rule.py` -> some_rule."""
    m = re.search(r"`([a-z_]+)(?:\.py)?`", entry.get("summary", ""))
    return m.group(1) if m else entry.get("lane", "")


def chart_climb(ratings: dict, t: dict, out: Path) -> None:
    """Estimated rating per generation, with the rated opponents it was measured against."""
    gens = ratings.get("generations", [])
    if len(gens) < 2:
        return
    xs = [g["gen"] for g in gens]
    ys = [g["rating"] for g in gens]
    lo = [g["rating"] - g["plus_minus_95"] for g in gens]
    hi = [g["rating"] + g["plus_minus_95"] for g in gens]
    first, last = gens[0], gens[-1]

    fig = new_figure(t, 460)
    heading(
        fig,
        t,
        f"{len(gens) - 1} merged changes took it from about {round(first['rating'], -1)} "
        f"to about {round(last['rating'], -1)}",
        f"Estimated rating per generation, from {ratings['games_per_anchor']} games each against "
        "Maia 1100 and Maia 1300. Band: 95% interval.",
    )
    ax = add_axes(fig, top_px=74, bottom_px=52, left_px=56, right_px=96)
    style(ax, t)
    anchors = [(1100, "Maia 1100"), (1300, "Maia 1300")]
    y0 = min(min(lo), 1100) - 25
    y1 = max(max(hi), 1100) + 40
    for rating, label in anchors:
        if y0 <= rating <= y1 + 60:
            ax.axhline(rating, color=t["muted"], lw=1, ls=(0, (4, 3)), zorder=1)
            ax.annotate(
                label,
                (xs[-1], rating),
                xytext=(14, 0),
                textcoords="offset points",
                va="center",
                color=t["muted"],
                fontsize=11,
                annotation_clip=False,
            )
            y1 = max(y1, rating + 20)
    ax.fill_between(xs, lo, hi, color=t["blue"], alpha=0.16, lw=0, zorder=2)
    ax.plot(xs, ys, color=t["blue"], lw=2, zorder=3, solid_capstyle="round")
    dots(ax, t, xs, ys, t["blue"])

    # Name the three biggest steps up.
    steps = sorted(
        ((gens[i]["rating"] - gens[i - 1]["rating"], i) for i in range(1, len(gens))), reverse=True
    )
    for gain, i in steps[:3]:
        if gain < 15:
            continue
        ax.annotate(
            f"+ {rule_name(gens[i])}",
            (xs[i], ys[i]),
            xytext=(-6, 12),
            textcoords="offset points",
            ha="right",
            color=t["text"],
            fontsize=10.5,
        )
    ax.annotate(
        f"seed, {first['ifs']} ifs",
        (xs[0], ys[0]),
        xytext=(0, -20),
        textcoords="offset points",
        ha="left",
        color=t["text"],
        fontsize=11,
    )
    ax.annotate(
        f"now, {last['ifs']} ifs",
        (xs[-1], ys[-1]),
        xytext=(12, 0),
        textcoords="offset points",
        ha="left",
        va="center",
        color=t["text"],
        fontsize=11,
        fontweight="bold",
        annotation_clip=False,
    )
    ax.set_xlim(xs[0] - 0.4, xs[-1] + 0.4)
    ax.set_ylim(y0, y1)
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=14))
    axis_label(ax, t, x="generation (one merged change each)", y="rating")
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
    """Score against each opponent: the seed rulebook, then the latest generation."""
    before, after = _scores(calibrations.get("seed", {})), _scores(calibrations.get("now", {}))
    rows = [(key, label) for key, label in SCORECARD_ORDER if key in after]
    if not rows:
        return
    row = 30
    fig = new_figure(t, 128 + row * len(rows))
    verdict = _verdicts(calibrations.get("now", {}))
    simple = {"random", "greedy"}  # the unrated bots, named as a group to keep the title short
    beaten = [label for k, label in rows if verdict.get(k) == "beats" and k not in simple]
    if any(verdict.get(k) == "beats" for k in simple):
        beaten.insert(0, "the simple bots")
    even = [label for k, label in rows if verdict.get(k) == "even"]
    games = _games(calibrations.get("now", {}))
    title = f"It beats {_join(beaten)}" if beaten else "Who it beats"
    if even:
        title += f", and is now even with {_join(even)}"
    heading(
        fig,
        t,
        title,
        f"Score against each opponent (wins plus half the draws), {games} games each. "
        "Bold: a win beyond the margin of error.",
    )
    h = fig.get_size_inches()[1] * 72
    for i, (label, color) in enumerate(
        [("hand-written seed", t["before"]), (calibrations["now_label"], t["blue"])]
    ):
        x = 16 + i * 170
        fig.text((x + 6) / WIDTH, 1 - 70 / h, "●", color=color, fontsize=13, va="center")
        fig.text((x + 22) / WIDTH, 1 - 70 / h, label, color=t["text"], fontsize=11, va="center")
    ax = add_axes(fig, top_px=92, bottom_px=36, left_px=128, right_px=64)
    style(ax, t, grid="x")
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(0, 1)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_yticks(range(len(rows)), [label for _, label in rows])
    ax.tick_params(axis="y", colors=t["text"])
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.axvline(0.5, color=t["muted"], lw=1, ls=(0, (4, 3)), zorder=1)
    for i, (key, _) in enumerate(rows):
        a = after[key]
        b = before.get(key)
        if b is not None:
            ax.plot([b, a], [i, i], color=t["grid"], lw=4, zorder=2, solid_capstyle="round")
            dots(ax, t, [b], [i], t["before"], zorder=3)
        dots(ax, t, [a], [i], t["blue"], zorder=4)
        ax.annotate(
            f"{a:.0%}",
            (1, i),
            xytext=(10, 0),
            textcoords="offset points",
            va="center",
            color=t["text"],
            fontsize=11,
            fontweight="bold" if verdict.get(key) == "beats" else "normal",
            annotation_clip=False,
        )
    save(fig, out)


def chart_lanes(ledger: list[dict], t: dict, out: Path) -> None:
    """Per lane: how many submissions were merged and how many were rejected."""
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
    "climb": ("ratings", chart_climb),
    "scorecard": ("calibrations", chart_scorecard),
    "lanes": ("ledger", chart_lanes),
}
OLD_CHARTS = ("hero", "progress", "gates")


def load_data(state: Path) -> dict:
    snapshot = RESULTS / "swarm"
    if state.exists():  # refresh the published copy of the swarm's records
        snapshot.mkdir(parents=True, exist_ok=True)
        for name in ("history.csv", "ledger.jsonl"):
            if (state / name).exists():
                shutil.copyfile(state / name, snapshot / name)
    ratings = RESULTS / "ratings.json"
    # The newest full calibration, bench/results/calibration-genN.json, against the seed's.
    by_gen = {
        int(m.group(1)): f
        for f in RESULTS.glob("calibration-gen*.json")
        if (m := re.fullmatch(r"calibration-gen(\d+)\.json", f.name))
    }
    seed = RESULTS / "calibration-seed.json"
    latest = max(by_gen) if by_gen else None
    return {
        "ratings": json.loads(ratings.read_text()) if ratings.exists() else {},
        "calibrations": {
            "seed": json.loads(seed.read_text()) if seed.exists() else {},
            "now": json.loads(by_gen[latest].read_text()) if latest is not None else {},
            "now_label": f"generation {latest}",
        },
        "ledger": load_ledger(snapshot / "ledger.jsonl"),
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--state", type=Path, default=LIVE_STATE, help="the swarm's state folder")
    p.add_argument("--out", type=Path, default=REPO / "docs" / "img")
    args = p.parse_args(argv)
    plt.rcParams.update({"svg.fonttype": "path", "font.family": "sans-serif"})
    data = load_data(args.state)
    for name in OLD_CHARTS:
        for mode in THEMES:
            (args.out / f"{name}-{mode}.svg").unlink(missing_ok=True)
    for name, (source, draw) in CHARTS.items():
        for mode, theme in THEMES.items():
            out = args.out / f"{name}-{mode}.svg"
            draw(data[source], theme, out)
            if out.exists():
                print(f"wrote {out.relative_to(REPO) if out.is_relative_to(REPO) else out}")


if __name__ == "__main__":
    main()
