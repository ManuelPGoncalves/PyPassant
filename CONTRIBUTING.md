# Contributing

PyPassant is an experiment: how far can a swarm of agents get at chess with nothing but
rules? The swarm writes the rulebook (`src/pypassant/modules/` and
`src/pypassant/knowledge/`), and the README's numbers are about what it wrote. There are
three ways to help:

- **Bugs and small fixes** to the board, the CLI, the referee, the benchmarks or the docs.
  Open an issue or a pull request. For anything bigger, open an issue first.
- **A rule that wins games.** If you've found something the swarm missed, let us know:
  [describe your rule](../../issues/new?template=rule_idea.yml), with your test result if
  you have one. Then open a pull request that passes the [rule checklist](#the-rule-checklist)
  below. Ideas without a result are welcome too.
- **Anything else**, such as a new swarm feature or a change to the rules of the
  experiment: open an issue to talk it over, or try it in a fork. The README's
  [Fork it](README.md#fork-it) section shows where to start.

This is a side project, so replies can be slow.

## Set up

```bash
git clone https://github.com/<you>/pypassant && cd pypassant
make install      # .venv with pypassant and the dev tools
make test         # about 20 seconds
make lint
```

You need Python 3.11 or newer. A code fix should come with a test when it can, and
`make test` and `make lint` must pass. A docs fix needs none of that.
`src/pypassant/runtime/` enforces the rules of the experiment, so changes there need extra
care.

## The rule checklist

A hand-written rule has to clear the same bar as the swarm's rules, plus a review.
[docs/writing-rules.md](docs/writing-rules.md) walks through writing one. The pull
request template repeats this list.

**It follows the rules of the experiment.** `make test` checks all of these:
`tests/test_rules.py` reads your code, and `tests/test_validity.py` runs it.

- [ ] It learns about the position only from the `view` it is given, and looks at most one
      move ahead, with `view.after(move)`. No search, no boards of its own, no moving
      pieces.
- [ ] It uses no engines, opening books or tablebases, no files, network or subprocesses,
      and nothing private from the runtime.
- [ ] It has no learned weights. Its numbers come from chess knowledge, not from a training
      or tuning run, and they live in plain Python you can read. The rulebook is `.py`
      files only, each under 64 KiB, with no encoded data.
- [ ] It is deterministic: the same position gets the same move, whatever the hash seed
      and whatever the engine saw before.
- [ ] It is fast. Each rule stays under half of its 0.25-second budget, and a whole move
      takes under 100 ms on average.
- [ ] It never raises an error, and it proposes only legal moves.

**It wins games.**

- [ ] `make sprt` against main ends in `H1 (accept)` with the default bounds [0, +10]. It
      stops as soon as the test decides, or at 3,000 game pairs: at most about 15 minutes
      on 8 cores. Paste the last lines into the pull request. For a simplification that
      keeps the same strength with less code, run `make sprt ELO0=-6 ELO1=2` instead.

**It is easy to review.**

- [ ] One idea per file in `src/pypassant/modules/`, with a docstring that says what the
      rule looks for and why it helps.
- [ ] Each proposal's reason explains the move to a player ("castle the king to safety and
      connect the rooks"), because the board shows these reasons.
- [ ] `make lint` and `make test` pass.

**What happens next**

1. CI runs the checks below. A maintainer then runs the SPRT again with a different seed,
   which plays a fresh set of openings. One lucky pass at 5% risk happens about once in
   twenty tries; two independent passes, about once in four hundred.
2. If it passes, the rule is merged into main and credited to you. Its docstring says it
   was written by a person, and the release notes list it, so you can always check which
   rules the swarm wrote.
3. Hand-written rules stay on main. The swarm's own lines (the `zero` and `head-start`
   branches) never get them, so the experiment stays clean.

## What CI checks

Every pull request, and every push to main, `zero` or `head-start`, runs two jobs:

1. **Lint and tests** on Python 3.11 and 3.13. These include the rules of the experiment
   and the validity checks above.
2. **No regressions** (`bench/regress.py`), against the base of the pull request:
   - a smoke match against the random mover, with no illegal, crashed or late moves
     and at least 90% of the points;
   - both versions choose a move in the same 600 positions. If every move matches, play
     hasn't changed and the job ends here. A pull request that doesn't touch the
     rulebook fails if play changed at all, unless a maintainer adds the
     `changes-play` label;
   - if play changed, a 400-pair match against the base, which fails only if your branch
     is clearly weaker (its whole 95% interval below zero). Both versions also solve the
     5,000 hidden puzzles; the scores are reported, and a drop of more than two points
     is flagged.

   A maintainer can add the `sprt` label to run the full SPRT in CI as well, with its own
   seed. The job summary shows every result.

`make regress` runs the same checks against main on your own machine.

By contributing you agree that your work is released under the [MIT license](LICENSE).
