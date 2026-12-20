#!/usr/bin/env python3
"""Stand-in for a Claude session, to test the swarm plumbing for free.

Makes a small random edit to a rule's priority (or does nothing) and prints a
result in the same JSON shape `claude -p --output-format json` uses.
"""

import json
import random
import re
from pathlib import Path

rng = random.Random()
target = Path("src/pypassant/modules") / rng.choice(
    ["center_control.py", "develop_and_castle.py", "passed_pawns.py"]
)
text = target.read_text()
numbers = list(re.finditer(r"(?<![\w.])([1-9]\d)(?![\w.])", text))
if rng.random() < 0.2 or not numbers:
    result = "NO SUBMISSION: nothing worth trying (fake agent)"
else:
    m = rng.choice(numbers)
    new = str(max(1, int(m.group(1)) + rng.choice([-15, -10, 10, 15])))
    target.write_text(text[: m.start()] + new + text[m.end() :])
    result = f"SUBMIT: fake tweak of {target.name}: {m.group(1)} -> {new}"
print(
    json.dumps(
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "result": result,
            "num_turns": 1,
            "total_cost_usd": 0.0,
        }
    )
)
