"""Charts for the README, drawn from the swarm's history and ledger.

    python bench/plot.py                       # reads ../pypassant-swarm/state, writes docs/img
    python bench/plot.py --state PATH --out DIR

Each chart is written twice, as NAME-light.svg and NAME-dark.svg; the README shows the one
that matches the reader's theme with a <picture> element. Needs matplotlib:
`pip install -e ".[plots]"`.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEFAULT_STATE = REPO.parent / "pypassant-swarm" / "state"

THEMES = {
    "light": {
        "surface": "#ffffff",
        "text": "#191919",
        "muted": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "blue": "#257de0",
        "orange": "#f47230",
    },
    "dark": {
        "surface": "#191919",
        "text": "#efefef",
        "muted": "#9c9c9c",
        "grid": "#303030",
        "axis": "#474747",
        "blue": "#338ced",
        "orange": "#e76624",
    },
}

LANES = ["tactics", "defense", "endgames", "positional", "arbiter", "steward"]

GATES = {
    "merge": "merge conflict",
    "diff": "no changes",
    "paths": "edited outside the rulebook",
    "tests": "tests failed",
    "speed": "too slow",
    "smoke": "failed the smoke match",
    "size": "steward change didn't shrink it",
    "judge": "judge error",
}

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


def gate_label(entry: dict) -> str:
    if entry.get("gate") == "sprt":
        inconclusive = "inconclusive" in entry.get("reason", "")
        return "SPRT: inconclusive" if inconclusive else "SPRT: not stronger"
    return GATES.get(entry.get("gate", ""), entry.get("gate", "other"))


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


def chart_hero(history: list[dict], t: dict, out: Path) -> None:
    """Elo over the seed rulebook against the number of if statements, one point per generation."""
    pts = []
    for r in history:
        elo, ifs = num(r["elo_vs_seed"]), num(r["ifs"])
        if elo is None or ifs is None:
            continue
        lo = num(r["elo_vs_seed_lo"])
        hi = num(r["elo_vs_seed_hi"])
        pts.append((ifs, elo, elo if lo is None else lo, elo if hi is None else hi, int(r["gen"])))
    if not pts:
        return
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    last = pts[-1]

    fig = new_figure(t, 440)
    if len(pts) == 1:
        title = f"The seed rulebook: {last[0]:.0f} if statements"
    else:
        title = f"Generation {last[4]}: {last[1]:+.0f} Elo, with {last[0]:.0f} if statements"
    heading(
        fig,
        t,
        title,
        "One point per merged change, in order. Bars: 95% interval from 200 game pairs vs seed.",
    )
    ax = add_axes(fig, top_px=70, bottom_px=52)
    style(ax, t)
    ax.axhline(0, color=t["axis"], linewidth=1, zorder=1)
    ax.vlines(xs, [p[2] for p in pts], [p[3] for p in pts], color=t["blue"], alpha=0.35, lw=2)
    ax.plot(xs, ys, color=t["blue"], lw=2, zorder=3, solid_capstyle="round")
    dots(ax, t, xs, ys, t["blue"])

    span_x = max(max(xs) - min(xs), 10)
    lo_y = min(min(p[2] for p in pts), 0)
    hi_y = max(max(p[3] for p in pts), 10)
    pad_y = (hi_y - lo_y) * 0.12
    ax.set_xlim(min(xs) - span_x * 0.08, max(xs) + span_x * 0.12)
    ax.set_ylim(lo_y - pad_y, hi_y + pad_y)

    ax.annotate(
        "seed",
        (pts[0][0], pts[0][1]),
        xytext=(-8, -16),
        textcoords="offset points",
        ha="right",
        color=t["text"],
        fontsize=11,
    )
    if len(pts) > 1:
        ax.annotate(
            f"gen {last[4]}",
            (last[0], last[1]),
            xytext=(0, 14),
            textcoords="offset points",
            ha="center",
            color=t["text"],
            fontsize=11,
            fontweight="bold",
        )
    axis_label(ax, t, x="if statements in the rulebook", y="Elo vs the seed rulebook")
    save(fig, out)


def chart_progress(history: list[dict], t: dict, out: Path) -> None:
    """Two panels over generations: Elo vs seed (with its interval) and hidden puzzle accuracy."""
    gens = [int(r["gen"]) for r in history]
    elo = [num(r["elo_vs_seed"]) for r in history]
    lo = [num(r["elo_vs_seed_lo"]) for r in history]
    hi = [num(r["elo_vs_seed_hi"]) for r in history]
    puz = [num(r["puzzle_accuracy"]) for r in history]

    fig = new_figure(t, 560)
    heading(
        fig,
        t,
        "Progress per generation",
        "A generation is one merged change. Both measures are hidden from the agents.",
    )
    top = add_axes(fig, top_px=100, bottom_px=318)
    bottom = add_axes(fig, top_px=318, bottom_px=52)
    show_dots = len(gens) <= 40

    keep = [
        (g, e, a if a is not None else e, b if b is not None else e)
        for g, e, a, b in zip(gens, elo, lo, hi, strict=True)
        if e is not None
    ]
    style(top, t)
    if keep:
        g, e, a, b = zip(*keep, strict=True)
        top.fill_between(g, a, b, color=t["blue"], alpha=0.16, lw=0)
        top.plot(g, e, color=t["blue"], lw=2, zorder=3)
        if show_dots:
            dots(top, t, g, e, t["blue"])
    top.axhline(0, color=t["axis"], linewidth=1, zorder=1)
    top.set_title(
        "Elo vs the seed rulebook (95% interval)", loc="left", color=t["text"], fontsize=12, pad=10
    )

    pk = [(g, p) for g, p in zip(gens, puz, strict=True) if p is not None]
    style(bottom, t)
    if pk:
        g, p = zip(*pk, strict=True)
        bottom.plot(g, p, color=t["blue"], lw=2, zorder=3)
        if show_dots:
            dots(bottom, t, g, p, t["blue"])
        span = max(max(p) - min(p), 4)
        bottom.set_ylim(min(p) - span * 0.25, max(p) + span * 0.25)
        bottom.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    bottom.set_title(
        "Hidden puzzles solved (5,000 Lichess puzzles, first move)",
        loc="left",
        color=t["text"],
        fontsize=12,
        pad=10,
    )

    xmax = max(gens + [1])
    for ax in (top, bottom):
        ax.set_xlim(-0.3, xmax + 0.3)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=10))
    top.tick_params(labelbottom=False)
    top.spines["bottom"].set_visible(False)
    axis_label(bottom, t, x="generation")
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


def chart_gates(ledger: list[dict], t: dict, out: Path) -> None:
    """Where rejected submissions stopped, most common gate first."""
    counts = Counter(gate_label(e) for e in ledger if not e.get("accepted"))
    if not counts:
        return
    items = counts.most_common()
    row = 34
    fig = new_figure(t, 100 + row * len(items))
    heading(
        fig,
        t,
        "Where rejected changes stopped",
        "The judge's gates run cheapest first: merge, tests, speed, smoke match, then SPRT.",
    )
    ax = add_axes(fig, top_px=68, bottom_px=32, left_px=232, right_px=64)
    style(ax, t, grid="x")
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(0, items[0][1])
    ax.set_ylim(len(items) - 0.5, -0.5)
    ax.set_yticks(range(len(items)), [label for label, _ in items])
    ax.tick_params(axis="y", colors=t["text"])
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=6))
    for i, (_, n) in enumerate(items):
        hbar(ax, i, 0, n, t["orange"])
        ax.annotate(
            str(n),
            (n, i),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=t["muted"],
            fontsize=11,
            annotation_clip=False,
        )
    save(fig, out)


CHARTS = {
    "hero": ("history", chart_hero),
    "progress": ("history", chart_progress),
    "lanes": ("ledger", chart_lanes),
    "gates": ("ledger", chart_gates),
}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--state", type=Path, default=DEFAULT_STATE, help="the swarm's state folder")
    p.add_argument("--out", type=Path, default=REPO / "docs" / "img")
    args = p.parse_args(argv)
    plt.rcParams.update({"svg.fonttype": "path", "font.family": "sans-serif"})
    data = {
        "history": load_history(args.state / "history.csv"),
        "ledger": load_ledger(args.state / "ledger.jsonl"),
    }
    for name, (source, draw) in CHARTS.items():
        for mode, theme in THEMES.items():
            out = args.out / f"{name}-{mode}.svg"
            draw(data[source], theme, out)
            if out.exists():
                print(f"wrote {out.relative_to(REPO) if out.is_relative_to(REPO) else out}")
    print(f"{len(data['history']) - 1} generations, {len(data['ledger'])} verdicts")


if __name__ == "__main__":
    main()
