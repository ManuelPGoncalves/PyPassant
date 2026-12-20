"""The fixed runtime.

Everything in this package is off-limits to the agents that grow the rulebook.
It owns the rules of the experiment: what a module may see (`view.BoardView`),
how modules are called (`loader`), and how a move is finally chosen (`engine`).
"""
