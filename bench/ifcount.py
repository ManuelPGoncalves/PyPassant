#!/usr/bin/env python3
"""Count the if statements in the rulebook: the number on the README's x-axis.

Counts every `if` and `elif` (statements, conditional expressions and
comprehension filters) and `match` case in src/pypassant/modules.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

RULEBOOK = Path(__file__).resolve().parents[1] / "src" / "pypassant" / "modules"


def count_file(path: Path) -> dict:
    source = path.read_text()
    tree = ast.parse(source)
    ifs = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.IfExp, ast.match_case)):
            ifs += 1
        elif isinstance(node, ast.comprehension):
            ifs += len(node.ifs)
    loc = sum(
        1 for line in source.splitlines() if line.strip() and not line.strip().startswith("#")
    )
    return {"ifs": ifs, "lines": loc}


def count(root: Path = RULEBOOK) -> dict:
    files = {p.name: count_file(p) for p in sorted(root.glob("*.py"))}
    rules = [n for n in files if not n.startswith("_") and n != "arbiter.py"]
    return {
        "ifs": sum(f["ifs"] for f in files.values()),
        "lines": sum(f["lines"] for f in files.values()),
        "rule_modules": len(rules),
        "files": files,
    }


if __name__ == "__main__":
    result = count()
    if "--json" in sys.argv:
        print(json.dumps(result, indent=2))
    else:
        for name, f in result["files"].items():
            print(f"  {name:<24} {f['ifs']:>4} ifs  {f['lines']:>5} lines")
        print(
            f"rulebook: {result['ifs']} if statements, {result['lines']} lines, "
            f"{result['rule_modules']} rule modules"
        )
