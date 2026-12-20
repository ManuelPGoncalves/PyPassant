"""Lint for the rules of the experiment: rule modules get their information
from the BoardView and nowhere else. No boards of their own, no engines,
no files, no network, no poking at private runtime internals."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "src" / "pypassant"
CHECKED = sorted((ROOT / "modules").glob("*.py")) + sorted((ROOT / "knowledge").glob("*.py"))

FORBIDDEN_MODULES = {
    "subprocess",
    "socket",
    "os",
    "sys",
    "importlib",
    "ctypes",
    "multiprocessing",
    "threading",
    "urllib",
    "http",
    "requests",
    "pickle",
    "marshal",
    "shelve",
    "builtins",
    "inspect",
    "gc",
    "numpy",
    "torch",
    "tensorflow",
    "jax",
    "onnx",
}
FORBIDDEN_CHESS = {
    "Board",
    "BaseBoard",
    "engine",
    "pgn",
    "polyglot",
    "syzygy",
    "gaviota",
    "variant",
}
FORBIDDEN_CALLS = {
    "open",
    "eval",
    "exec",
    "compile",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "vars",
    "globals",
    "locals",
}
ALLOWED_RUNTIME = {"pypassant.runtime.protocol", "pypassant.runtime.view"}


def violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found = []
    for node in ast.walk(tree):
        where = f"{path.name}:{getattr(node, 'lineno', '?')}"
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top in FORBIDDEN_MODULES:
                    found.append(f"{where} imports {alias.name}")
                if alias.name.startswith("chess.") and alias.name.split(".")[1] in FORBIDDEN_CHESS:
                    found.append(f"{where} imports {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.split(".")[0] in FORBIDDEN_MODULES:
                found.append(f"{where} imports from {mod}")
            if mod == "chess" and any(a.name in FORBIDDEN_CHESS for a in node.names):
                found.append(f"{where} imports a board/engine from chess")
            if mod.startswith("chess.") and mod.split(".")[1] in FORBIDDEN_CHESS:
                found.append(f"{where} imports from {mod}")
            if mod.startswith("pypassant.runtime") and mod not in ALLOWED_RUNTIME:
                found.append(f"{where} imports runtime internals ({mod})")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("_") and not (
                node.attr.startswith("__") and node.attr.endswith("__")
            ):
                found.append(f"{where} touches private attribute .{node.attr}")
            if node.attr.startswith("__") and node.attr in {
                "__dict__",
                "__class__",
                "__globals__",
                "__subclasses__",
                "__getattribute__",
                "__code__",
                "__closure__",
                "__builtins__",
            }:
                found.append(f"{where} touches {node.attr}")
            if (
                isinstance(node.value, ast.Name)
                and node.value.id == "chess"
                and node.attr in FORBIDDEN_CHESS
            ):
                found.append(f"{where} uses chess.{node.attr}")
            if node.attr in {"push", "push_uci", "push_san", "set_fen", "set_board_fen"}:
                found.append(f"{where} calls .{node.attr} (moving pieces is the runtime's job)")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                found.append(f"{where} calls {node.func.id}()")
    return found


@pytest.mark.parametrize("path", CHECKED, ids=lambda p: p.name)
def test_module_follows_the_rules(path):
    assert violations(path) == []


def test_lint_catches_cheating(tmp_path):
    bad = tmp_path / "cheat.py"
    bad.write_text(
        "import chess\nimport chess.engine\nimport subprocess\n"
        "def propose(view):\n"
        "    b = view._board\n"
        "    b.push(None)\n"
        "    c = chess.Board()\n"
        "    open('weights.bin')\n"
    )
    problems = violations(bad)
    assert len(problems) >= 5, problems
