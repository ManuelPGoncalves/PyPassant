# Contributing

PyPassant is an experiment: how far can a swarm of agents get at chess with nothing but
rules? To keep the answer honest, only the swarm writes the rulebook
(`src/pypassant/modules/` and `src/pypassant/knowledge/`).

**Welcome:** bug reports, and small fixes to the board, the CLI, the referee, the
benchmarks and the docs. For anything bigger, open an issue first.

**Not merged:** hand-written rules, changes to the rules of the experiment, and new swarm
features. Try those in a fork: that is what forks are for, and the README's
[Fork it](README.md#fork-it) section shows where to start.

This is a side project, so replies can be slow.

## Set up

```bash
git clone https://github.com/<you>/pypassant && cd pypassant
make install      # .venv with pypassant and the dev tools
make test         # about 10 seconds
make lint
```

Python 3.11 or newer. A fix needs a test for what it changes, and `make test` and
`make lint` passing. `src/pypassant/runtime/` enforces the rules of the experiment, so
changes there need extra care.

By contributing you agree that your work is released under the [MIT license](LICENSE).
