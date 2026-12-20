# pypassant

**A chess engine made of if statements.** No search tree. No neural network. No weights.
Just rules you can read, like *"if a capture wins material after all the trades, take it."*

You've seen the meme: someone tries to program chess with a giant if/else chain,
and everyone laughs because there are 10^120 possible games. pypassant takes the joke
seriously. How far can readable rules get you?

The idea comes from Hugging Face's [PyBot](https://github.com/huggingface/pybot), a chatbot
with "no weights, no training, just if-else branches, regex patterns and lookup tables",
written by a swarm of AI agents. pypassant applies the same approach to chess. The rulebook
starts small (written by hand), and the plan is for a swarm of Claude agents to grow it.
A rule is merged only if it wins games against the current version.

Every move pypassant plays comes with the rule that chose it:

```
$ pypassant explain "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"

   score  move     module               reason
 1001000  Qxf7#    mate_in_one          Qxf7# is checkmate  [checkmate]
     120  Bxf7+    win_material         Bxf7+ wins the pawn (+100)  [+100 material]
      10  Qe2      escape_threat        Qe2 saves the queen on h5
     ...
plays Qxf7# (chosen-by mate_in_one: Qxf7# is checkmate)
```

## Status

Milestone 1 is done: a playable UCI engine with 10 rule modules and an arbiter, plus a
trusted referee and benchmark. The agent swarm is next.

| Baseline (seed rulebook)                   |                                    |
| ------------------------------------------ | ---------------------------------- |
| Rulebook size                              | **52 if statements**, 312 lines    |
| vs. random mover (200 games)               | 200 wins                           |
| vs. greedy capturer (200 games)            | 199 wins, 1 loss                   |
| Lichess puzzles, first move (5,000 sample) | 41.3% overall                      |
| ...mate in 1 / hanging piece               | 100% / 93.9%                       |
| ...mate in 2 / forks / discovered attacks  | 28.3% / 23.2% / 19.8%              |
| Time per move                              | a few milliseconds                 |

Both anchors are too weak to measure progress from here. Calibrated anchors (Stockfish at
fixed skill levels) and a Lichess bot account will provide real ratings. The one loss above
shows what rules without lookahead can't see: the engine let a knight deliver mate, because
it never looks at the opponent's replies. Teaching it patterns like that is the swarm's job.

## The rules of the experiment

1. **Modules propose, the arbiter picks.** Each file in
   [`src/pypassant/modules/`](src/pypassant/modules/) is a family of if/else rules. It looks at
   the position and proposes moves, each with a priority and a plain-English reason.
   [`arbiter.py`](src/pypassant/modules/arbiter.py) picks one.
2. **One move of lookahead, never more.** A rule may look at the position after *its own*
   candidate move (`view.after(move)`). It can never see the opponent's replies:
   `after()` and `legal_moves` raise `LookaheadError` on that position.
3. **Static questions only.** Rules may ask what is attacked, pinned, in check or checkmated,
   count material, and use static exchange evaluation (who wins the trade on one square).
4. **No weights, no engines, no network, no files.** Data tables (opening lines, piece values)
   are fine if they are plain Python in the repo.
5. **The runtime is off-limits.** [`src/pypassant/runtime/`](src/pypassant/runtime/) enforces
   these rules. Rule modules can't reach around it: a lint test
   ([`tests/test_rules.py`](tests/test_rules.py)) rejects code that builds its own board,
   moves pieces, imports engines, or touches private attributes.

## Install and play

```bash
git clone <this repo> && cd pypassant
make install          # creates .venv and installs pypassant
.venv/bin/pypassant   # speaks UCI on stdin/stdout
```

To play against it, add `.venv/bin/pypassant` as a UCI engine in any chess GUI, such as
[Cute Chess](https://cutechess.com/), [En Croissant](https://encroissant.org/) or Arena. Its
"engine output" shows the rule behind each move.

To see why it plays a move in any position:

```bash
.venv/bin/pypassant explain "<FEN>"
```

## Benchmarks and the judge

```bash
make test     # unit tests, tactics, UCI, rules lint, legality on 300 random positions
make bench    # 100 game pairs vs. each anchor + 5,000 puzzles + if count -> bench/results/
make ifs      # count the if statements in the rulebook
```

[`bench/referee.py`](bench/referee.py) is the trusted judge, and it owns the board. It plays
**game pairs** (the same opening twice with colors swapped) between any two UCI engines.
An illegal move, a crash or a move slower than 2 seconds loses the game. It reports Elo
with a 95% confidence interval and can run a **pentanomial SPRT**, the sequential test
Stockfish's Fishtest uses to decide whether a change really helps:

```bash
# SPRT: is the candidate better? (H0: +0 Elo, H1: +10 Elo, 5% error rates)
.venv/bin/python bench/referee.py pypassant@../candidate pypassant --sprt --pairs 3000
# Any UCI engine works:
.venv/bin/python bench/referee.py pypassant "uci:stockfish" --pairs 50
```

pypassant is deterministic, so the same opening always produces the same game. Every pair
therefore gets its own opening from [`bench/openings/balanced.txt`](bench/openings/), which
holds 10,000 level positions made by [`generate.py`](bench/openings/generate.py): random
sensible moves, equal material, nothing hanging. The referee refuses to reuse an opening,
because a replayed game adds no information and would make the statistics look stronger
than they are. A close call (a change worth a few Elo either way) takes about 3,000 games,
roughly 10 minutes on 8 cores.

Each benchmark run appends a row to [`bench/results/history.csv`](bench/results/), the data
for the chart this project exists to draw: **strength against number of if statements**.

## Roadmap

- **M2, the swarm.** Claude agents work in lanes, PyBot-style: openings, tactics, endgames,
  king safety and pawns, the arbiter, and a steward who keeps things tidy. Each agent writes
  a rule in its own git worktree. The judge runs the lint, then the tests, then a legality
  smoke test, then an SPRT against `main`. Only winners merge, one at a time; there is no
  peer-approval vote. A benchmark the agents never see (calibrated anchors and puzzles)
  tracks real progress. We'll start with one agent and add more only while the judge has
  spare capacity, and compare 1 vs. 4 vs. 8 agents on the same budget.
- **M3, launch.** A Lichess bot you can challenge, a browser demo that shows the rule behind
  every move, a public results dashboard, and a write-up. The result is worth publishing
  whether the curve climbs or plateaus.

## Prior art

- **PyBot and Legion** (Hugging Face, 2026): the swarm-built, weight-free chatbot this project imitates.
- **[darwin-chess](https://github.com/essedev/darwin-chess)** (2026): an LLM agent writes an
  alpha-beta engine in Rust, judged by a trusted referee. Its referee design shaped ours.
  Its engine searches; ours does not.
- **PARADISE** (Wilkins, 1979–82): about 200 production rules for chess tactics. It still used
  search to confirm its ideas.
- **Grandmaster-Level Chess Without Search** (DeepMind, 2024): no search, but 270M trained parameters.

As far as we know, nobody has yet built a pure rulebook (no search, no weights) grown by
an agent swarm and measured as it grows. If you know of one, please open an issue.

## Credits

Puzzles: a 5,000-puzzle sample of the [Lichess puzzle database](https://database.lichess.org/#puzzles)
(CC0). Board logic: [python-chess](https://github.com/niklasf/python-chess).

## License

MIT
