#!/usr/bin/env python3
"""Stand-in for a Claude session, to test the swarm plumbing for free.

Makes a small random edit to a rule's priority (or does nothing) and prints a
result in the same JSON shape `claude -p --output-format json` uses. On the zero
line its first session writes a small rule instead.
"""

import json
import random
import re
from pathlib import Path

rng = random.Random()
RULES = Path("src/pypassant/modules")

# The zero line starts with an empty rulebook: write a small first rule instead, the kind an
# agent might start with. If it is already there, tweak its priority like any other rule.
FIRST_RULE = '''"""Take a piece when the trades on that square come out ahead (fake agent)."""

from pypassant.runtime.protocol import Proposal


def propose(view):
    for move in view.legal_moves:
        if view.is_capture(move):
            gain = view.see(move)
            if gain > 0:
                yield Proposal(move, 50 + gain // 10, f"{view.san(move)} wins material")
'''


def report(result: str) -> None:
    """The last event of `claude -p --output-format stream-json`, which the swarm reads."""
    event = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": result,
        "num_turns": 1,
        "total_cost_usd": 0.0,
    }
    print(json.dumps(event))


def main() -> None:
    if Path(".zero-line").exists() and not (RULES / "fake_captures.py").exists():
        (RULES / "fake_captures.py").write_text(FIRST_RULE)
        report("SUBMIT: fake first rule: winning captures")
        return

    candidates = [
        n
        for n in (
            "center_control.py",
            "develop_and_castle.py",
            "passed_pawns.py",
            "fake_captures.py",
        )
        if (RULES / n).exists()
    ]
    target = RULES / rng.choice(candidates)
    text = target.read_text()
    numbers = list(re.finditer(r"(?<![\w.])([1-9]\d)(?![\w.])", text))
    if rng.random() < 0.2 or not numbers:
        result = "NO SUBMISSION: nothing worth trying (fake agent)"
    else:
        m = rng.choice(numbers)
        new = str(max(1, int(m.group(1)) + rng.choice([-15, -10, 10, 15])))
        target.write_text(text[: m.start()] + new + text[m.end() :])
        result = f"SUBMIT: fake tweak of {target.name}: {m.group(1)} -> {new}"
    report(result)


if __name__ == "__main__":
    main()
