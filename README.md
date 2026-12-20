# pypassant

**A chess engine made of if statements, written by a swarm of AI agents.**
No search tree. No neural network. No weights. Just rules you can read, like
*"if a capture wins material after all the trades, take it."*

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.svg">
  <img alt="Strength against rulebook size: each merged change adds a few if statements and some Elo over the hand-written seed rulebook" src="docs/img/hero-light.svg" width="720">
</picture>

You've seen the meme: someone tries to program chess with a giant if/else chain, and
everyone laughs because there are 10^120 possible games. pypassant takes the joke
seriously. **How far can readable rules get you?**

The idea comes from Hugging Face's [PyBot](https://github.com/huggingface/pybot), a
chatbot with "no weights, no training, just if-else branches, regex patterns and lookup
tables", written by a swarm of agents. pypassant applies the same approach to chess. We
wrote a small seed rulebook by hand. A swarm of Claude agents grows it, and a change is
merged only if it **wins more games** than the current rulebook.

Every move comes with the rule that chose it:

```
$ pypassant explain "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"

   score  move     module               reason
 1001020  Qxf7#    mate_in_one          Qxf7# is checkmate  [checkmate, agreed by 1 more (+20)]
     146  Bxf7+    win_material         Bxf7+ wins the pawn (+100)  [+100 material, agreed by 2 more (+26)]
       0  Qe2      safe_fallback        Qe2: no rule fired, safest quiet move
     ...
plays Qxf7# (chosen-by mate_in_one: Qxf7# is checkmate)
```

## Play it

```bash
git clone <this repo> && cd pypassant
make install                          # creates .venv and installs pypassant

.venv/bin/pypassant play              # a game in your terminal (you are white)
.venv/bin/pypassant play --color black
.venv/bin/pypassant explain "<FEN>"   # what would it play here, and why?
```

Type moves as `e4`, `Nf3`, `O-O` or `e2e4`. After each reply the engine names the rule
behind it (`pypassant plays d5   (opening_book: d5 is book)`). During a game, `why`
shows every move it considered, `hint` suggests a move for you, and `undo`, `flip`,
`fen`, `pgn`, `resign` and `quit` do what they say.

pypassant also speaks UCI. Add `.venv/bin/pypassant` as an engine in
[Cute Chess](https://cutechess.com/), [En Croissant](https://encroissant.org/) or Arena,
and its engine output shows the rule behind each move.

## Results so far

From the first two swarm runs on 2026-12-20: about 1¾ hours, 63 agent sessions and
37 judged changes, of which 13 merged. `make plots` redraws the charts.

|                                       | Seed (hand-written) | Generation 13 (swarm) |
| ------------------------------------- | ------------------- | --------------------- |
| If statements                         | 52                  | 106                   |
| Rule modules                          | 10                  | 18                    |
| Elo vs. the seed rulebook (95% CI)    | 0                   | **+238** (+204, +277) |
| Hidden Lichess puzzles, first move    | 41.3%               | **56.2%**             |
| ...forks                              | 23.2%               | 69.5%                 |
| ...mate in 2                          | 28.3%               | 39.3%                 |
| Score vs. Maia 1100 (100 games)       | 28%                 | **55%**               |
| Score vs. Stockfish at 1320 (100 games) | 17.5%             | **46.5%**             |

"Elo vs. the seed" comes from 200 game pairs against the seed rulebook. The agents
never see the puzzles or these matches. A generation is one merged change.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/progress-dark.svg">
  <img alt="Elo vs the seed rulebook and hidden puzzle accuracy, per generation" src="docs/img/progress-light.svg" width="720">
</picture>

### How strong is it?

We played both rulebooks against two ladders of rated opponents, 100 games per
opponent ([`bench/calibrate.py`](bench/calibrate.py)):

- **[Maia](https://github.com/CSSLab/maia-chess)**, neural networks trained to play like Lichess
  players of a given rating, run without search. Generation 13 beats Maia 1100 (55%)
  and loses to Maia 1300 (41%): about **1200 on Maia's scale**. The seed rulebook
  scored 28% against Maia 1100: about 1000.
- **Stockfish** at its weakest strength setting, `UCI_Elo` 1320: generation 13 scored
  46.5% and the seed 17.5%. That puts them at about **1300** and 1050 on Stockfish's own
  scale, which is not a human scale.

So the swarm's first 1¾ hours added roughly 200–250 rating points, which agrees with
the +238 Elo measured directly against the seed. Treat these as estimates: matches of
100 fast games, against bots rather than people, and each Maia plays somewhat closer
to the middle than the rating on its label. A Lichess bot account is next, for a
rating against real players.

## How the engine works

1. **Modules propose, the arbiter picks.** Each file in
   [`src/pypassant/modules/`](src/pypassant/modules/) is a family of if/else rules. It looks
   at the position and proposes moves, each with a priority and a plain-English reason.
   [`arbiter.py`](src/pypassant/modules/arbiter.py) scores the proposals and picks one.
2. **One move of lookahead, never more.** A rule may look at the position after *its own*
   candidate move. It can never see the opponent's replies: on that position, `after()`
   and `legal_moves` raise `LookaheadError`.
3. **Static questions only.** Rules may ask what is attacked, pinned, in check or
   checkmated, count material, and use static exchange evaluation (who wins the trades on
   one square).
4. **No weights, no engines, no network, no files.** Data tables (opening lines, piece
   values) are fine if they are plain Python in the repo.
5. **The runtime is off-limits.** [`src/pypassant/runtime/`](src/pypassant/runtime/)
   enforces these rules, and a lint test ([`tests/test_rules.py`](tests/test_rules.py))
   rejects code that builds its own board, moves pieces, imports engines, or touches
   private attributes.

## How the swarm works

Ten Claude Haiku 5.5 agents work in lanes, PyBot-style: **tactics**, **defense**,
**endgames**, **positional** play, the **arbiter**, and a **steward** who removes rules
that don't pull their weight. Each agent has its own git worktree. In each session it:

1. reads its notes and the verdict on its last change, including games it lost;
2. hunts for a weakness with practice puzzles (a different set from the hidden one);
3. writes **one** small rule and runs the tests and a quick match;
4. submits it to the judge.

The **judge** runs outside the agents' reach and checks each change in order, cheapest
check first: does it merge cleanly, do the tests pass, is it fast enough, does it beat a
random mover, and finally does it win more games than the current rulebook? That last
check is a sequential probability ratio test (SPRT), the method Stockfish's Fishtest uses,
played over up to 3,000 games from varied openings. There is no peer review and no
voting: games decide. Agents with a change in the queue sleep until its verdict arrives.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/lanes-dark.svg">
  <img alt="Merged and rejected submissions per lane" src="docs/img/lanes-light.svg" width="720">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/gates-dark.svg">
  <img alt="Which of the judge's checks stopped the rejected submissions" src="docs/img/gates-light.svg" width="720">
</picture>

### Run the swarm yourself

The swarm drives the [Claude Code](https://claude.com/claude-code) CLI. Bring your own
Anthropic API key. In our first run an agent session cost about $0.08 at Haiku 5.5
prices, so a full run of up to 400 sessions costs tens of dollars, not hundreds.
`swarm status` shows the running total.

```bash
export ANTHROPIC_API_KEY=...
.venv/bin/python -m swarm run --api-key --detach   # 10 agents, up to 8 hours, in the background
.venv/bin/python -m swarm status                   # every agent, the judge, and the scoreboard
.venv/bin/python -m swarm stop
make plots                                         # redraw the charts above (needs .[plots])
```

The run stops after 8 hours, after 25 rejections in a row, or after 400 agent sessions,
whichever comes first. Merges land on a `swarm/main` branch; merging that into `main` is
a human decision. [`swarm/README.md`](swarm/README.md) covers the options, the agents'
sandbox and its limits.

<details>
<summary><b>Benchmarks and the referee, in detail</b></summary>

```bash
make test     # unit tests, tactics, UCI, rules lint, legality on 300 random positions
make bench    # 100 game pairs vs. each anchor + 5,000 puzzles + if count -> bench/results/
make ifs      # count the if statements in the rulebook
.venv/bin/python bench/calibrate.py   # rate it against Maia and Stockfish (see bench/engines/)
```

[`bench/referee.py`](bench/referee.py) is the trusted referee, and it owns the board. It
plays **game pairs** (the same opening twice with colors swapped) between any two UCI
engines. An illegal move, a crash or a move slower than 2 seconds loses the game. It
reports Elo with a 95% confidence interval and can run a **pentanomial SPRT**:

```bash
# Is the candidate better? (H0: +0 Elo, H1: +10 Elo, 5% error rates)
.venv/bin/python bench/referee.py pypassant@../candidate pypassant --sprt --pairs 3000
# Any UCI engine works:
.venv/bin/python bench/referee.py pypassant "uci:stockfish" --pairs 50
```

pypassant is deterministic, so the same opening always produces the same game. Every
pair therefore gets its own opening from [`bench/openings/balanced.txt`](bench/openings/),
which holds 10,000 level positions made by [`generate.py`](bench/openings/generate.py):
random sensible moves, equal material, nothing hanging. The referee refuses to reuse an
opening, because a replayed game adds no information and would make the statistics look
stronger than they are. A close call takes about 3,000 games, roughly 10 minutes on 8 cores.

The seed rulebook against the two simple anchors, over 200 games each: 200 wins against
a random mover, and 199 wins and 1 loss against a greedy capturer. The one loss shows what
rules without lookahead can't see: the engine let a knight deliver mate, because it never
looks at the opponent's replies. Teaching it patterns like that is the swarm's job.

</details>

## Roadmap

- **More swarm runs**, until the curve flattens, lowering the judge's bar as gains get
  smaller. Then a swarm-size comparison: 1 vs. 4 vs. 10 agents on the same budget.
- **A Lichess bot** you can challenge, for a rating against real players.
- **Launch.** A browser demo that shows the rule behind every move, a public results
  page, and a write-up. The result is worth publishing whether the curve keeps climbing or
  flattens out.

## Prior art

- **PyBot** (Hugging Face, 2026): the swarm-built, weight-free chatbot this project
  imitates.
- **[darwin-chess](https://github.com/essedev/darwin-chess)** (2026): an LLM agent writes
  an alpha-beta engine in Rust, judged by a trusted referee. Its referee design shaped
  ours. Its engine searches; ours does not.
- **PARADISE** (Wilkins, 1979–82): about 200 production rules for chess tactics. It still
  used search to confirm its ideas.
- **Grandmaster-Level Chess Without Search** (DeepMind, 2024): no search, but 270M trained
  parameters.

As far as we know, nobody has yet built a pure rulebook (no search, no weights) grown by
an agent swarm and measured as it grows. If you know of one, please open an issue.

## Credits

Puzzles: samples of the [Lichess puzzle database](https://database.lichess.org/#puzzles)
(CC0). Board logic: [python-chess](https://github.com/niklasf/python-chess). Rules after
the seed were written by Claude Haiku 5.5 agents; each merge commit names the agent.

## License

MIT
