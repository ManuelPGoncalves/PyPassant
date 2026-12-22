#!/usr/bin/env python3
"""Rate pypassant against opponents of known strength.

    python bench/calibrate.py                                  # this checkout
    python bench/calibrate.py pypassant@../pypassant-swarm/worktrees/base --pairs 50

Plays game pairs against a ladder of anchors, weakest first, and stops climbing once
pypassant is outclassed twice in a row. Two kinds of rated anchor:

* Maia (maia-1100 ... maia-1900): neural networks trained to imitate Lichess players
  of that rating, played without search (one network evaluation per move). Their
  numbers are on the human Lichess scale, approximately: each Maia plays close to,
  not exactly at, the level it imitates.
* Stockfish with UCI_LimitStrength: its UCI_Elo is calibrated on an engine-rating
  scale, not a human one, and at our fast time control it plays weaker than its
  setting.

A match tells us how far apart two players are (Elo difference). Adding that to the
anchor's rating gives an implied rating. Anchor ladders are compressed (Maia-1900 is
not really 800 Elo stronger than Maia-1100, and Stockfish's limited levels shrink at
fast time controls), so lopsided matches overstate the rating. The estimate therefore
uses only the two matches on each scale whose score is closest to 50%.

--extra-anchor adds an engine whose rating was measured this way, such as an earlier
generation of the rulebook, to the human scale: a rung below Maia-1100 for rulebooks
that are still weak. Its own margin of error is added to the estimate's.

    python bench/calibrate.py pypassant@/tmp/gen5 --extra-anchor seed=pypassant@/tmp/gen0@1022+-21

Needs the engines built in bench/engines/ (see bench/engines/README.md).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINES = HERE / "engines"
LC0 = ENGINES / "lc0"
STOCKFISH = ENGINES / "stockfish"


def public(text: str) -> str:
    """Results get published: paths relative to the repo, and never the home folder."""
    return text.replace(str(HERE.parent) + "/", "").replace(str(Path.home()), "~")


def maia(rating: int) -> dict:
    weights = ENGINES / "maia" / f"maia-{rating}.pb.gz"
    return {
        "name": f"maia-{rating}",
        "spec": f"uci:{LC0} --weights={weights} --threads=1 @ nodes=1",
        "rating": rating,
        "scale": "Lichess (human)",
        "needs": [LC0, weights],
    }


def stockfish(elo: int) -> dict:
    return {
        "name": f"stockfish-{elo}",
        "spec": f"uci:{STOCKFISH} @ UCI_LimitStrength=true UCI_Elo={elo} Threads=1",
        "rating": elo,
        "scale": "Stockfish UCI_Elo",
        "needs": [STOCKFISH],
    }


LADDER = [
    {"name": "random", "spec": "random", "rating": None, "scale": "", "needs": []},
    {"name": "greedy", "spec": "greedy", "rating": None, "scale": "", "needs": []},
    *(maia(r) for r in (1100, 1300, 1500, 1700, 1900)),
    *(stockfish(e) for e in (1320, 1500, 1700, 2000)),
]


def extra_anchor(text: str) -> dict:
    """NAME=SPEC@RATING or NAME=SPEC@RATING+-MARGIN, on the human (Maia) scale. The spec
    may itself contain @ (pypassant@PATH): the rating is what follows the last one."""
    try:
        name, rest = text.split("=", 1)
        spec, rating = rest.rsplit("@", 1)
        rating, _, margin = rating.replace("±", "+-").partition("+-")
        anchor = {
            "name": name,
            "spec": spec,
            "rating": int(rating),
            "scale": "Lichess (human)",
            "needs": [],
        }
    except ValueError:
        msg = f"expected NAME=SPEC@RATING[+-MARGIN], not {text!r}"
        raise argparse.ArgumentTypeError(msg) from None
    if margin:
        anchor["plus_minus_95"] = int(margin)
    return anchor


def with_extras(ladder: list[dict], extras: list[dict]) -> list[dict]:
    """Extra anchors join their scale in rating order, so climbing still goes upward."""
    unrated = [a for a in ladder if a["rating"] is None]
    rated = sorted(
        (a for a in ladder + extras if a["rating"] is not None),
        key=lambda a: (a["scale"], a["rating"]),
    )
    return unrated + rated


def play(candidate: str, anchor: dict, pairs: int, seed: int, out: Path) -> dict:
    cmd = [
        sys.executable,
        str(HERE / "referee.py"),
        candidate,
        anchor["spec"],
        "--pairs",
        str(pairs),
        "--seed",
        str(seed),
        "--json",
        str(out),
    ]
    done = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if done.returncode != 0:  # engines are chatty on stderr; show it only on failure
        raise SystemExit(f"match against {anchor['name']} failed:\n{done.stderr[-2000:]}")
    return json.loads(out.read_text())


def implied_rating(anchor: dict, stats: dict) -> tuple[float, float] | None:
    """(rating, standard error) implied by a close match against a rated anchor."""
    score, elo, ci = stats.get("score"), stats.get("elo"), stats.get("elo_95")
    if anchor["rating"] is None or score is None or elo is None or not ci:
        return None
    if not 0.1 <= score <= 0.9 or None in ci:
        return None
    se = (ci[1] - ci[0]) / (2 * 1.96)
    anchor_se = anchor.get("plus_minus_95", 0) / 1.96  # a measured anchor's own error
    return anchor["rating"] + elo, math.hypot(se, anchor_se)


def summarize(rows: list[dict]) -> dict:
    """Per scale: the inverse-variance mean of the implied ratings from the (up to) two
    matches whose score is closest to 50%, the least distorted by ladder compression."""
    estimates = {}
    for scale in sorted({r["scale"] for r in rows if r["implied"]}):
        close = sorted(
            (r for r in rows if r["scale"] == scale and r["implied"]),
            key=lambda r: abs(r["stats"]["score"] - 0.5),
        )[:2]
        points = [r["implied"] for r in close]
        weights = [1 / max(se, 1) ** 2 for _, se in points]
        rating = sum(w * x for w, (x, _) in zip(weights, points, strict=True)) / sum(weights)
        se = math.sqrt(1 / sum(weights))
        estimates[scale] = {
            "rating": round(rating),
            "plus_minus_95": round(1.96 * se),
            "from": [r["anchor"] for r in close],
        }
        print(
            f"\nestimate on the {scale} scale: about {rating:.0f} (±{1.96 * se:.0f}), "
            f"from the closest matches ({', '.join(r['anchor'] for r in close)})"
        )
    return estimates


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("candidate", nargs="?", default="pypassant")
    p.add_argument("--pairs", type=int, default=50, help="game pairs per anchor")
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--only", help="comma-separated anchor names to play")
    p.add_argument("--out", type=Path, help="write the summary JSON here")
    p.add_argument(
        "--extra-anchor",
        type=extra_anchor,
        action="append",
        default=[],
        metavar="NAME=SPEC@RATING",
        help="another rated opponent on the human scale (repeatable), e.g. "
        "seed=pypassant@/tmp/gen0@1022+-21",
    )
    p.add_argument("--summarize", type=Path, help="re-summarize a saved result, play nothing")
    args = p.parse_args(argv)
    if args.summarize:
        saved = json.loads(args.summarize.read_text())
        saved["estimates"] = summarize(saved["matches"])
        args.summarize.write_text(public(json.dumps(saved, indent=2)) + "\n")
        return

    ladder = with_extras(LADDER, args.extra_anchor)
    if args.only:
        wanted = set(args.only.split(","))
        ladder = [a for a in ladder if a["name"] in wanted]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = args.out or HERE / "results" / f"calibration-{stamp}.json"
    tmp = out.with_suffix(".match.json")

    rows, outclassed = [], {}
    print(f"{'anchor':<16} {'scale':<18} {'W-D-L':>10} {'score':>6}  elo diff     implied")
    for anchor in ladder:
        missing = [str(n) for n in anchor["needs"] if not Path(n).exists()]
        if missing:
            print(f"{anchor['name']:<16} skipped: missing {', '.join(missing)}")
            continue
        # Climb each scale until pypassant scores under 10% twice in a row.
        if outclassed.get(anchor["scale"], 0) >= 2:
            continue
        result = play(args.candidate, anchor, args.pairs, args.seed, tmp)
        s = result["stats"]
        wdl = result["wdl"]
        implied = implied_rating(anchor, s)
        if s.get("score") is not None and s["score"] < 0.1:
            outclassed[anchor["scale"]] = outclassed.get(anchor["scale"], 0) + 1
        else:
            outclassed[anchor["scale"]] = 0
        elo = "n/a" if s.get("elo") is None else f"{s['elo']:+.0f}"
        ci = s.get("elo_95") or [None, None]
        ci_text = "" if None in ci else f" [{ci[0]:+.0f}, {ci[1]:+.0f}]"
        print(
            f"{anchor['name']:<16} {anchor['scale']:<18} "
            f"{wdl.get('W', 0):>3}-{wdl.get('D', 0)}-{wdl.get('L', 0):<3} "
            f"{s.get('score') or 0:>6.1%}  {elo}{ci_text:<14} "
            + (f"~{implied[0]:.0f}" if implied else "")
        )
        rows.append(
            {
                "anchor": anchor["name"],
                "spec": anchor["spec"],
                "rating": anchor["rating"],
                "scale": anchor["scale"],
                "wdl": wdl,
                "forfeits": result.get("forfeits", {}),
                "stats": s,
                "implied": implied,
            }
        )
    tmp.unlink(missing_ok=True)

    estimates = summarize(rows)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        public(
            json.dumps(
                {
                    "candidate": args.candidate,
                    "pairs": args.pairs,
                    "matches": rows,
                    "estimates": estimates,
                },
                indent=2,
            )
        )
        + "\n"
    )
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
