"""The rulebook.

Each module here (except ``arbiter`` and helpers starting with ``_``) is one
family of if/else rules. It defines ``propose(view)`` and returns the moves it
likes, each with a priority and a plain-English reason. The arbiter picks one.

This package is what the agent swarm edits. The runtime is not.
"""
