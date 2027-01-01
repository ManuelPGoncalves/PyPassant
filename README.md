<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/banner-dark.png">
  <img alt="PyPassant: a chess engine made of if statements, written by a swarm of AI agents. No search, no neural network, no weights. Beside the title, a few lines of the engine's own code about where to put a knight." src="docs/img/banner-light.png">
</picture>

<p align="center">
  <a href="https://github.com/ManuelPGoncalves/PyPassant/releases/latest"><img alt="Latest release: generation 31, about 1200 Elo" src="https://img.shields.io/badge/latest-generation%2031%20%C2%B7%20about%201200%20Elo-f47230"></a>
  <a href="https://lichess.org/@/PyPassant"><img alt="Play it on Lichess" src="https://img.shields.io/badge/Lichess-play%20it-257de0"></a>
  <a href="https://github.com/ManuelPGoncalves/PyPassant/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ManuelPGoncalves/PyPassant/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-257de0">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-257de0">
</p>

<h3 align="center"><i>What happens when you ask a swarm of AI agents to build a chess engine<br>using nothing but Python and if statements?</i></h3>

We tried it. The agents started from an **empty rulebook**: an engine that plays random
moves. Seven and a half hours, 265 agent sessions and 31 merged changes later, it plays
at about **1200** on a human scale. It never loses to a random mover, beats Maia 1100, a
neural network trained to play like 1100-rated people, and plays Stockfish at its weakest
setting to an even score. Nobody wrote a single rule by hand.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/game-dark.gif">
  <img alt="A game on the PyPassant board. PyPassant, with the white pieces, plays Stockfish at strength 1320 and mates it in 17 moves. After each move the side panel names the rule that chose it, for example double_attack: checks the king from b5 and attacks the pawn on c5, and lists the other ideas it weighed with their scores." src="docs/img/game-light.gif">
</picture>

<p align="center"><i>PyPassant (white) mates Stockfish 1320 in 17 moves. After every move the board
shows the rule that chose it and every other idea it weighed.<br>Stockfish's moves were typed in
by hand, so the board calls that side "You".</i></p>

```bash
pip install git+https://github.com/ManuelPGoncalves/PyPassant
pypassant board        # opens a chess board in your browser: play it
```

## The experiment

You've seen the meme: someone tries to program chess as a giant if/else chain, and
everyone laughs, because there are more possible chess games than atoms in the universe.
PyPassant takes the joke seriously. **How far can readable rules get you, if a swarm of
agents writes them?**

The idea comes from Hugging Face's [PyBot](https://github.com/huggingface/pybot), a
chatbot with "no weights, no training, just if-else branches, regex patterns and lookup
tables", written by a swarm of agents. PyPassant does the same for chess:

1. **The rulebook starts empty.** Every rule is a small Python file that suggests moves.
   With no rules, the engine plays a random legal move.
2. **Each agent owns a lane:** tactics, defense, endgames, positional play, the arbiter
   that picks among the suggestions, or the steward, who deletes what doesn't pull its
   weight. In each session an agent studies the games it lost, writes **one** change,
   tests it and submits it.
3. **A judge plays games.** It pits the change against the current rulebook, game pair
   after game pair (the same opening twice, colors swapped), until a sequential test
   (SPRT, the method Stockfish's [Fishtest](https://tests.stockfishchess.org/) uses)
   decides. A change merges only if it **wins more games**. No review, no voting.

The rules of the game, enforced by the runtime and a lint test:

- **One move of lookahead, never more.** A rule may look at the board after its own move,
  but never at the opponent's replies. It can ask "is this piece attacked?" but not "what
  would they play?". So: no search tree.
- **No neural network, no weights, no engine calls.** Data tables are fine if they are
  plain Python in the repo.
- **The agents never see the benchmarks.** The rating matches and the 5,000 puzzles below
  are played outside their reach.

## How strong is it?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/climb-dark.svg">
  <img alt="Score against three opponents over seven and a half hours of swarm time, 500 games per point. Against a random mover it goes from 49% to 99% in the first four minutes and stays near 100%. Against Maia 1100 it climbs from 4% to 36% in the first hour, 54% after six and 56% at the end. Against Stockfish 1320 it climbs from 1% to 31% in the first hour and 51% after six, and ends at 49%. Ten Haiku agents ran the first three hours, five or six Sonnet agents the next three, and four Opus agents the last hour and a half. The last merge came at 6.8 hours." src="docs/img/climb-light.svg" width="720">
</picture>

The opponents, from weakest:

- **A random mover** plays any legal move. The empty rulebook *is* a random mover, so it
  starts at 50%.
- **[Maia](https://github.com/CSSLab/maia-chess)** bots are neural networks trained on
  millions of human games from Lichess to play like people of a given rating. Maia 1100
  plays like a typical 1100-rated Lichess player. Against Maia 1100 and 1300, PyPassant
  rates about **1200**.
- **[Stockfish](https://stockfishchess.org/)** is the strongest chess engine there is. Its
  handicap mode plays at a set strength; 1320 is the weakest setting it allows.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/scorecard-dark.svg">
  <img alt="Generation 31's score against each opponent over 500 games: random mover 99.6%, greedy capturer 99.8%, Maia 1100 56% (a win beyond the margin of error), Stockfish 1320 49%, Maia 1300 48%, Maia 1500 42%, Stockfish 1500 28%, Maia 1700 35%, Maia 1900 32%, Stockfish 1700 16%, Stockfish 2000 9%." src="docs/img/scorecard-light.svg" width="720">
</picture>

Generation 31, the engine you install, won 496 of 500 games against the random mover and
drew the other four, and won 499 of 500 against a greedy bot that mates in one when it can
and otherwise grabs the biggest piece in reach. It beats Maia 1100 beyond the margin of
error (56%) and is even with Maia 1300 (48%) and Stockfish 1320 (49%). Stronger bots still
win, but not every game: it scores 32% against Maia 1900 and 9% against Stockfish 2000. On
Stockfish's own scale it rates about 1320.

On 5,000 Lichess puzzles it finds the right first move 55% of the time (a random mover:
6%), and 46% of the time in the mate-in-two puzzles. These estimates come from fast games
against bots, not people.

**On Lichess** it plays as [PyPassant](https://lichess.org/@/PyPassant). After about 700
rated games in its first week, it was rated about **1250 in blitz** and
**1410 in rapid**, and its blitz rating stayed between 1190 and 1315 all week. Nearly all of
its opponents were other bots, so these aren't ratings against people yet. They also depend
on who's in each pool: PyPassant plays exactly the same moves at any speed, so the gap
between blitz and rapid comes from the opponents, not from the engine.

## By the numbers

| | |
| --- | --- |
| Swarm time | 7½ hours: six one-hour runs, then an hour and a half of Opus agents |
| Agents | 13, each with its own lane and its own notes. Claude Haiku 5.5 ran ten of them for three hours, Claude Sonnet 5.5 nine (five or six at a time) for the next three, and Claude Opus 5.5 four for the last hour and a half. A model that took over an agent read the notes the previous one left. |
| Agent sessions | 265 (175 Haiku, 68 Sonnet, 22 Opus) |
| Changes submitted and judged | 184 |
| Changes merged | 31, about one in six |
| Games the judge played to decide them | 101,936 |
| The rulebook today | 14 rules, 224 if statements, 1,544 lines of Python |
| Cost | about $64 at API prices ($11 Haiku, $34 Sonnet, $20 Opus) |

Most of the climb came in the first hour, when the obvious ideas were still there to find:
take free material, mate in one, develop the pieces, save a piece that's attacked, stop a
threatened mate. After that, merges slowed to between one and four an hour. The Sonnet
agents mostly refined the arbiter: finishing won endings, steering clear of forks, favoring
moves that create threats. The steward deleted a rule that another had made redundant.
The Opus agents added a rule that makes passed pawns in endings, and taught the arbiter to
see forks by queens, rooks and bishops.

## How it picks a move

1. **Every rule suggests moves**, each with a priority and a reason. A rule is one small
   file in [`src/pypassant/modules/`](src/pypassant/modules/): `tactics_win.py` suggests
   mates and captures that win material, `development.py` castles and brings pieces out,
   `defense_hanging.py` saves pieces that are attacked, and so on.
2. **The arbiter scores each suggestion:** the rule's priority, minus the material the
   opponent could then win from our other pieces, plus a few points for a better square,
   more room to move, or a new threat. The agents wrote the arbiter too.
3. **The highest score is played.**

In the game above, before 9.Bb5+, the top ideas were:

| Move | Suggested by | Rule's points | Risk | Better square | Room to move | New threat | Score |
| ---- | ------------ | ------------- | ---- | ------------- | ------------ | ---------- | ----- |
| **Bb5+** | `double_attack`: "checks the king from b5 and attacks the pawn on c5" | 99 | 0 | −1 | | +6 | **104** |
| O-O | `development`: "castle the king to safety and connect the rooks" | 50 | 0 | +7 | −2 | +6 | 61 |
| Bf4 | `development`: "bring a bishop out onto an open diagonal" | 30 | 0 | +5 | +4 | | 39 |

Stockfish answered 9...Kd8 and then took the bishop with its queen, which lost the queen
to 11.Nxb5.

`pypassant explain "<FEN>"` prints the full list for any position.

## Did a head start help?

We ran the experiment twice. Before the swarm existed, Claude wrote a small starting
rulebook in one go: 52 if statements, about 1020 on the same scale. A first swarm grew it
to about 1170 in 13 merges.

Then we started over from nothing: the run this page is about. After seven and a half
hours the from-zero engine beats the head-start engine head to head, 59% over 500 games,
so the head start wasn't needed. Both runs are branches of this repo:
[`zero`](../../tree/zero) (from nothing) and [`head-start`](../../tree/head-start). The
engine you install is the `zero` line's.

## Play it

```bash
pip install git+https://github.com/ManuelPGoncalves/PyPassant

pypassant board                  # a chess board in your browser
pypassant play                   # a game in your terminal
pypassant explain "<FEN>"        # what would it play here, and why?
pypassant                        # a UCI engine, for any chess GUI
```

`pypassant board` runs a small server on your own computer, on 127.0.0.1 only, and opens
the board in your browser. Drag or click to move. `Hint` shows what PyPassant would play in
your place, and clicking a rule's name shows its code. Options: `--color black`,
`--fen "<FEN>"`, `--port`, `--no-browser`.

In the terminal, type moves as `e4`, `Nf3`, `O-O` or `e2e4`. `why`, `hint`, `undo`,
`flip`, `fen`, `pgn`, `resign` and `quit` do what they say.

As a UCI engine, add `pypassant` to [Cute Chess](https://cutechess.com/),
[En Croissant](https://encroissant.org/) or Arena. Its engine output names the rule behind
each move.

**On Lichess:** challenge [PyPassant on Lichess](https://lichess.org/@/PyPassant). Open its
profile and press **Challenge to a game**. It plays standard chess from bullet to 30
minutes a side, casual or rated, and always keeps a game free for people, even while it's
playing a bot. It runs on a small server, so it's online most of the time.

## Run your own swarm

Clone your fork, run `make install`, and bring your own Anthropic API key:

```bash
export ANTHROPIC_API_KEY=...
python -m swarm init-zero                                     # an empty rulebook, on a `zero` branch
python -m swarm run --line zero --api-key --hours 1 --detach  # ten Haiku agents for an hour
python -m swarm status --line zero                            # every agent, the judge, the scoreboard
python -m swarm stop --line zero
```

An hour of ten Haiku agents cost about $4 here, an hour of five Sonnet agents about $12,
and an hour of four Opus agents about $14. Without `--line zero`, the swarm grows the
engine you installed instead. Change the lanes, the prompts or the model, and see how far
your agents get.
[`swarm/README.md`](swarm/README.md) covers the options, the agents' sandbox and its limits.

## Fork it

Everything here is yours to take.

- **Write rules by hand.** [docs/writing-rules.md](docs/writing-rules.md) walks through a
  complete one in about ten minutes, and `make sprt` tells you whether it wins games.
  Found one that does? [Let us know](../../issues/new?template=rule_idea.yml) and open a
  pull request. A rule that passes the
  [rule checklist](CONTRIBUTING.md#the-rule-checklist) is merged and credited to you,
  marked as written by a person so the swarm's work stays easy to tell apart.
- **Build a different engine.** Swap the rulebook for yours and keep the board, the
  referee and the swarm.

Found a bug in the board, the CLI or the benchmarks?
[Open an issue](../../issues/new?template=bug_report.yml). See
[CONTRIBUTING.md](CONTRIBUTING.md).

## Is 1200 the ceiling?

In theory, no. In practice, the swarm is finding it harder. Against Maia 1100, the first
hour took PyPassant from 4% to 36%; the next five hours added only 18 points more. In the
fifth hour, almost half the sessions ended with nothing to submit: the agents called their
lanes "saturated" for one-move rules. The judge agrees, more politely, by rejecting five
changes in six.

So we tried a stronger model. Four Claude Opus 5.5 agents worked for an hour and a half
and wrote 16 changes. Two merged, together worth about 8 Elo head to head (from 54% to 56%
against Maia 1100). Most of the rest made a difference smaller than the judge can measure,
and the last three didn't change a single move in 188 games each. A more patient judge
didn't help either: re-testing five near misses against a tighter bound turned up no
hidden gains.

What we won't try: a second move of lookahead. It would almost certainly help, and it
would turn PyPassant into a search engine, the one thing this experiment rules out.

Every generation that ships gets a [release](../../releases), and the badge at the top
always points to the latest.

## ⭐ Star it

The judge merges a change only if it wins games. We're easier to please: if a chess engine
made of if statements made you smile, a star will do. It also tells us whether to give the
swarm more hours.

## Benchmarks in detail

<details>
<summary><b>Tests, the referee and the ratings</b></summary>

```bash
make test     # unit tests, tactics, UCI, the rules lint, legality on random positions
make sprt     # does your working tree beat main?
make bench    # 100 game pairs vs. each simple anchor + 5,000 puzzles + if count
make ratings  # play swarm generations against fixed opponents (needs bench/engines/)
make plots    # redraw the README charts (needs .[plots])
python bench/calibrate.py   # play the whole Maia and Stockfish ladder
```

[`bench/referee.py`](bench/referee.py) is the trusted referee, and it owns the board. It
plays **game pairs** (the same opening twice, colors swapped) between any two UCI engines.
An illegal move, a crash or a move slower than 2 seconds loses the game. It reports Elo
with a 95% confidence interval and can run a **pentanomial SPRT**:

```bash
python bench/referee.py pypassant@../candidate pypassant --sprt --pairs 3000
python bench/referee.py pypassant "uci:stockfish" --pairs 50   # any UCI engine works
```

PyPassant is deterministic, so the same opening always produces the same game. Every pair
therefore gets its own opening from [`bench/openings/balanced.txt`](bench/openings/):
10,000 level positions, made by [`generate.py`](bench/openings/generate.py) from random
sensible moves with equal material and nothing hanging. A close call takes about 3,000
games, roughly 10 minutes on 8 cores.

**The ratings.** [`bench/calibrate.py`](bench/calibrate.py) plays a ladder of rated
opponents: Maia 1100 to 1900, run without search (one network evaluation per move), and
Stockfish with `UCI_LimitStrength` from 1320 to 2000. Stockfish's `UCI_Elo` is an engine
scale, not a human one. Ladders are compressed (Maia 1900 is not really 800 points
stronger than Maia 1100), so lopsided matches overstate a rating, and each estimate uses
only the two matches closest to 50%.
[`bench/rate_generations.py`](bench/rate_generations.py) plays swarm generations against
the same opponents from the same openings, for the chart at the top. The engines are built
from source: see [`bench/engines/README.md`](bench/engines/README.md). The swarm's own
records (every merge, every rejection, and when each run started and stopped) are in
[`bench/results/swarm-zero/`](bench/results/swarm-zero/).

</details>

## Roadmap

- **Play in the browser, no install:** the engine is pure Python, so it can run in a web
  page.
- **A rating against people.** The [Lichess bot](https://lichess.org/@/PyPassant) has
  mostly played other bots so far. Challenge it!
- **A fair model comparison:** Haiku, Sonnet and Opus with the same budget, each from an
  empty rulebook.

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

As far as we know, nobody had built a pure rulebook (no search, no weights) grown from
nothing by an agent swarm and measured as it grows. If you know of one, please open an
issue.

## Credits

Every rule in [`src/pypassant/modules/`](src/pypassant/modules/) was written by Claude
Haiku 5.5, Claude Sonnet 5.5 and Claude Opus 5.5 agents; each merge commit on the `zero`
branch names its agent. Puzzles: samples of the [Lichess puzzle database](https://database.lichess.org/#puzzles)
(CC0). Board logic and piece drawings: [python-chess](https://github.com/niklasf/python-chess).
Rating opponents: [Maia](https://github.com/CSSLab/maia-chess) and
[Stockfish](https://stockfishchess.org/).

## License

[MIT](LICENSE)
