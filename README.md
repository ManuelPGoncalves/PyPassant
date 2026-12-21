<h1 align="center">PyPassant</h1>

<p align="center">
  <b>A chess engine made of if statements, written by a swarm of AI agents.</b><br>
  No search. No neural network. No weights. Just rules you can read, like<br>
  <i>"if a capture wins material after all the trades, take it."</i>
</p>

<p align="center">
  <a href="https://github.com/ManuelPGoncalves/pypassant/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ManuelPGoncalves/pypassant/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-257de0">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-257de0">
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/board-dark.png">
  <img alt="The pypassant board in a browser. pypassant has just taken a hanging knight with exf3. The side panel says the move was chosen by the win_material rule, lists the other ideas it weighed with their scores, and breaks the winning score of 253 into its parts: 20 from the rule, plus 320 for the knight, minus 100 for the pawn left hanging on f3, plus 13 because two other rules agreed." src="docs/img/board-light.png">
</picture>

<p align="center"><i>Every move comes with the rule that chose it, the other ideas it weighed, and how
each one scored. Click a rule's name to read its code.</i></p>

```bash
pip install git+https://github.com/ManuelPGoncalves/pypassant
pypassant board        # opens a chess board in your browser
```

## The idea

You've seen the meme: someone tries to program chess as a giant if/else chain, and
everyone laughs, because there are more possible chess games than atoms in the
universe. pypassant takes the joke seriously. **How far can readable rules get you?**

The idea comes from Hugging Face's [PyBot](https://github.com/huggingface/pybot), a
chatbot with "no weights, no training, just if-else branches, regex patterns and lookup
tables", written by a swarm of agents. pypassant does the same for chess. We wrote a
small seed rulebook by hand. A swarm of Claude agents grows it, and a change is merged
only if it **wins more games** than the rulebook it replaces.

## How strong is it?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/climb-dark.svg">
  <img alt="Estimated rating per generation: from about 1020 for the hand-written seed to about 1170 after 13 merged changes, crossing the Maia 1100 line along the way." src="docs/img/climb-light.svg" width="720">
</picture>

In its first 1¾ hours the swarm merged 13 changes, and the rating went from about
**1020 to about 1170**. The scale is Maia's: [Maia](https://github.com/CSSLab/maia-chess)
bots are neural networks trained to play like Lichess players of a given rating, so
"1200" means "about as strong as Maia 1200", which is roughly a 1200 Lichess player.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/scorecard-dark.svg">
  <img alt="Score against each opponent over 500 games, seed then generation 13: random mover 99.9% then 99.9%, greedy capturer 99.8% then 99.8%, Maia 1100 31.2% then 50.5%, Stockfish 1320 18.2% then 47.3%, Maia 1300 23.3% then 39.6%, Maia 1500 18.9% then 34%, Stockfish 1500 8.9% then 23.3%, Maia 1700 15.5% then 27.8%, Maia 1900 13.4% then 31.8%, Stockfish 1700 4.1% then 14%, Stockfish 2000 8.6% (generation 13 only)." src="docs/img/scorecard-light.svg" width="720">
</picture>

It wins 499 of 500 games against a random mover and against a greedy capturer. Over
500 games it now plays Maia 1100 to an even score (50.5%, up from 31% for the seed), and
Stockfish at its weakest setting (1320) too: 47%, inside the margin of error. Everything
stronger still wins, but it scores better against every opponent than the seed did. Over the same 13 changes, the 5,000 hidden Lichess puzzles it solves
(first move) went from 41% to 56%, and the fork puzzles from 23% to 70%. The agents
never see these puzzles or matches.

These are estimates from fast games against bots, not people. A Lichess bot account,
for a rating against real players, is next.

## How it picks a move

1. **Every rule suggests moves.** A rule is one small Python file in
   [`src/pypassant/modules/`](src/pypassant/modules/). Here is the seed's opening rule,
   simplified:

   ```python
   if move_number <= 15:
       if move castles:                          suggest it, 45 points, "castles"
       elif a knight leaves home for c3 or f3:   suggest it, 30 points, "develops a knight"
       elif a bishop leaves home:                suggest it, 25 points, "develops a bishop"
   ```

2. **The arbiter scores each suggestion:** the rule's points, plus the material it
   captures, minus anything it leaves hanging, plus the points of other rules that
   suggest the same move. Checkmate beats everything.
3. **The highest score is played.** If no rule has an idea, a fallback plays the
   quietest safe move.

In the screenshot above, after 1.e4 d5 2.Nf3 dxe4 3.Bc4, white's knight on f3 is
hanging:

| Move | Suggested by | Rule's points | Captures | Left hanging | Other rules agree | Score |
| ---- | ------------ | ------------- | -------- | ------------ | ----------------- | ----- |
| **exf3** | `win_material` | 20 | +320 (knight) | −100 (pawn on f3) | +13 | **253** |
| Be6 | `develop_and_castle` | 25 | | | +29 | 54 |
| Nf6 | `develop_and_castle` | 30 | | | +10 | 40 |

The rules of the experiment, enforced by the runtime and a lint test:

- **One move of lookahead, never more.** A rule may look at the board after its own
  move, but never at the opponent's replies. It can ask "is this piece attacked?" but
  not "what would they play?".
- **Static questions only:** attacks, pins, checks, material, and who wins the trades on
  one square.
- **No weights, no engines, no network.** Data tables, such as opening lines, are fine
  if they are plain Python in the repo.

## How the swarm grows it

Ten Claude Haiku 5.5 agents each own a lane: **tactics**, **defense**, **endgames**,
**positional** play, the **arbiter**, and a **steward** who removes rules that don't
pull their weight. In each session an agent reads the games its last change lost,
writes **one** small rule, tests it, and submits it.

A **judge** outside the agents' reach plays the change against the current rulebook,
game pair after game pair (same opening, colors swapped), until a sequential
probability ratio test (SPRT, the method Stockfish's [Fishtest](https://tests.stockfishchess.org/)
uses) decides. There is no review and no voting: games decide.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/lanes-dark.svg">
  <img alt="Submissions per lane, merged and rejected. 13 of 37 changes were merged." src="docs/img/lanes-light.svg" width="720">
</picture>

Run it yourself with your own Anthropic API key. An agent session cost about $0.08 in
the first run, so a full 8-hour run of up to 400 sessions costs tens of dollars.

```bash
export ANTHROPIC_API_KEY=...
python -m swarm run --api-key --detach   # 10 agents, up to 8 hours, in the background
python -m swarm status                   # every agent, the judge, and the scoreboard
python -m swarm stop
```

Merges land on a `swarm/main` branch, and merging that into `main` is a human decision.
[`swarm/README.md`](swarm/README.md) covers the options, the agents' sandbox and its limits.

## Fork it

pypassant is an experiment, so only the swarm writes its rulebook: hand-written rules
are not merged here. Everything else is yours to take.

- **Run your own swarm** on your own API key (above). Change the lanes, the prompts or
  the model, and see how far your agents get.
- **Write rules by hand** in your fork. [docs/writing-rules.md](docs/writing-rules.md)
  walks through a complete one in about ten minutes, and `make sprt` tells you whether
  it wins games.
- **Build a different engine.** Swap the rulebook for yours and keep the board, the
  referee and the swarm.

Found a bug in the board, the CLI or the benchmarks?
[Open an issue](../../issues/new?template=bug_report.yml). See
[CONTRIBUTING.md](CONTRIBUTING.md).

## Play it

```bash
pip install git+https://github.com/ManuelPGoncalves/pypassant

pypassant board                  # a chess board in your browser
pypassant play                   # a game in your terminal
pypassant explain "<FEN>"        # what would it play here, and why?
pypassant                        # a UCI engine, for any chess GUI
```

`pypassant board` runs a small server on your own computer, on 127.0.0.1 only, and
opens the board in your browser. Drag or click to move. `Hint` shows what pypassant
would play in your place. Options: `--color black`, `--fen "<FEN>"`, `--port`,
`--no-browser`.

In the terminal, type moves as `e4`, `Nf3`, `O-O` or `e2e4`. `why`, `hint`, `undo`,
`flip`, `fen`, `pgn`, `resign` and `quit` do what they say.

As a UCI engine, add `pypassant` to [Cute Chess](https://cutechess.com/),
[En Croissant](https://encroissant.org/) or Arena. Its engine output names the rule
behind each move.

To work on the code, clone the repo and run `make install`: it creates `.venv` with
everything the tests need.

## Benchmarks in detail

<details>
<summary><b>Tests, the referee and the calibration</b></summary>

```bash
make test     # unit tests, tactics, UCI, the rules lint, legality on random positions
make sprt     # does your working tree beat main?
make bench    # 100 game pairs vs. each simple anchor + 5,000 puzzles + if count
make ratings  # rate every swarm generation against Maia (needs bench/engines/)
make plots    # redraw the README charts (needs .[plots])
python bench/calibrate.py   # play the whole Maia and Stockfish ladder
```

[`bench/referee.py`](bench/referee.py) is the trusted referee, and it owns the board. It
plays **game pairs** (the same opening twice, colors swapped) between any two UCI
engines. An illegal move, a crash or a move slower than 2 seconds loses the game. It
reports Elo with a 95% confidence interval and can run a **pentanomial SPRT**:

```bash
python bench/referee.py pypassant@../candidate pypassant --sprt --pairs 3000
python bench/referee.py pypassant "uci:stockfish" --pairs 50   # any UCI engine works
```

pypassant is deterministic, so the same opening always produces the same game. Every
pair therefore gets its own opening from [`bench/openings/balanced.txt`](bench/openings/):
10,000 level positions, made by [`generate.py`](bench/openings/generate.py) from random
sensible moves with equal material and nothing hanging. A close call takes about 3,000
games, roughly 10 minutes on 8 cores.

**The ratings.** [`bench/calibrate.py`](bench/calibrate.py) plays a ladder of rated
opponents: Maia 1100 to 1900, run without search (one network evaluation per move), and
Stockfish with `UCI_LimitStrength` from 1320 to 2000. Stockfish's `UCI_Elo` is an
engine scale, not a human one. Ladders are compressed (Maia 1900 is not really 800
points stronger than Maia 1100), so lopsided matches overstate a rating. Each estimate
therefore uses only the two matches closest to 50%.
[`bench/rate_generations.py`](bench/rate_generations.py) rates every generation against
Maia 1100 and 1300 from the same openings, for the chart at the top. The engines are
built from source: see [`bench/engines/README.md`](bench/engines/README.md).

</details>

## Roadmap

- **Play in the browser, no install:** the engine is pure Python, so it can run in a web
  page.
- **A Lichess bot** you can challenge, for a rating against real players.
- **More swarm runs**, until the curve flattens, and a comparison of swarms: Haiku vs.
  Sonnet agents, and 1 vs. 4 vs. 10 agents on the same budget.

## Prior art

- **PyBot** (Hugging Face, 2026): the swarm-built, weight-free chatbot this project
  imitates.
- **[darwin-chess](https://github.com/essedev/darwin-chess)** (2026): an LLM agent writes
  an alpha-beta engine in Rust, judged by a trusted referee. Its referee design shaped
  ours. Its engine searches; ours does not.
- **PARADISE** (Wilkins, 1979–82): about 200 production rules for chess tactics. It still
  used search to confirm its ideas.
- **Grandmaster-Level Chess Without Search** (DeepMind, 2024): no search, but 270 million
  trained parameters.

As far as we know, nobody had built a pure rulebook (no search, no weights) grown by an
agent swarm and measured as it grows. If you know of one, please open an issue.

## Credits

Puzzles: samples of the [Lichess puzzle database](https://database.lichess.org/#puzzles)
(CC0). Board logic and piece drawings: [python-chess](https://github.com/niklasf/python-chess).
Rating anchors: [Maia](https://github.com/CSSLab/maia-chess) and
[Stockfish](https://stockfishchess.org/). Rules after the seed were written by Claude
Haiku 5.5 agents; each merge commit names its agent.

## License

[MIT](LICENSE)
