"""Discovers rule modules and calls them under the runtime's rules."""

from __future__ import annotations

import dataclasses
import importlib
import pkgutil
import time
import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from types import ModuleType

import chess

from pypassant.runtime import default_arbiter
from pypassant.runtime.protocol import Proposal
from pypassant.runtime.view import BoardView

#: Default time budget per module per move. A module that takes longer has its
#: proposals discarded for that move (the referee separately forfeits engines
#: that are slow to move).
MODULE_BUDGET_S = 0.25

ProposeFn = Callable[[BoardView], Iterable[Proposal]]


@dataclass(frozen=True)
class RuleModule:
    name: str
    propose: ProposeFn
    lane: str = ""


@dataclass
class ModuleReport:
    """What happened when the modules were asked about one position."""

    timings: dict[str, float] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    timeouts: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)


def discover(package: str = "pypassant.modules") -> tuple[list[RuleModule], ModuleType]:
    """Import every rule module in `package` plus its arbiter.

    Returns (rule modules sorted by name, arbiter module). Modules whose name
    starts with ``_`` are helpers, and ``arbiter`` is the arbiter; neither is a rule.
    A module can opt out with ``ENABLED = False``. A rulebook without an arbiter
    gets the runtime's default one: the highest priority wins. An empty rulebook
    is allowed; the engine then plays a random legal move.
    """
    pkg = importlib.import_module(package)
    rules: list[RuleModule] = []
    names = sorted(info.name for info in pkgutil.iter_modules(pkg.__path__))
    for name in names:
        if name.startswith("_") or name == "arbiter":
            continue
        mod = importlib.import_module(f"{package}.{name}")
        propose = getattr(mod, "propose", None)
        if not callable(propose) or not getattr(mod, "ENABLED", True):
            continue
        rules.append(RuleModule(name, propose, getattr(mod, "LANE", "")))
    if "arbiter" not in names:
        return rules, default_arbiter
    arbiter = importlib.import_module(f"{package}.arbiter")
    if not callable(getattr(arbiter, "choose", None)):
        raise TypeError(f"{package}.arbiter must define choose(view, proposals)")
    return rules, arbiter


def gather(
    view: BoardView, modules: list[RuleModule], budget_s: float = MODULE_BUDGET_S
) -> tuple[list[Proposal], ModuleReport]:
    """Ask every module for proposals; drop anything illegal, slow or broken."""
    report = ModuleReport()
    legal = set(view.legal_moves)
    proposals: list[Proposal] = []
    for mod in modules:
        start = time.perf_counter()
        try:
            got = list(mod.propose(view) or ())
        except Exception:
            report.timings[mod.name] = time.perf_counter() - start
            report.errors[mod.name] = traceback.format_exc(limit=4)
            continue
        elapsed = time.perf_counter() - start
        report.timings[mod.name] = elapsed
        if elapsed > budget_s:
            report.timeouts.append(mod.name)
            continue
        for p in got:
            if (
                not isinstance(p, Proposal)
                or not isinstance(p.move, chess.Move)
                or p.move not in legal
                or not isinstance(p.priority, int)
            ):
                report.rejected.append(f"{mod.name}: {p!r}")
                continue
            proposals.append(dataclasses.replace(p, module=mod.name))
    return proposals, report
