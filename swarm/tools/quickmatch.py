#!/usr/bin/env python3
"""Quick, noisy sanity check: your working tree vs the rulebook you started from.

20 game pairs on one core. A real verdict needs thousands of games; this only
catches changes that are badly broken or wildly better.
"""

from __future__ import annotations

import argparse
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pairs", type=int, default=20)
    args = p.parse_args()
    base = os.environ.get("SWARM_BASE", "HEAD")
    with tempfile.TemporaryDirectory() as tmp:
        archive = subprocess.run(
            ["git", "archive", base, "src"], cwd=ROOT, capture_output=True, check=True
        ).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
        cmd = [
            sys.executable,
            str(ROOT / "bench" / "referee.py"),
            f"pypassant@{ROOT}",
            f"pypassant@{tmp}",
            "--pairs",
            str(args.pairs),
            "--concurrency",
            "1",
            "--seed",
            str(random.randint(1, 10**6)),
            "--quiet",
            "--json",
            os.path.join(tmp, "r.json"),
        ]
        subprocess.run(cmd, check=True)
        import json

        r = json.loads(Path(tmp, "r.json").read_text())
    s = r["stats"]
    print(
        f"your tree vs start: W/D/L {r['wdl']}  score {s['score']}  "
        f"elo {s['elo']} {s['elo_95']}  forfeits {r['forfeits'] or 'none'}"
    )
    print("(20 pairs is noise-level evidence; the judge plays up to 1,500 pairs)")


if __name__ == "__main__":
    main()
