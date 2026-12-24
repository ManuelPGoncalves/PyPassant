# Writing a rule

A rule is one Python file in [`src/pypassant/modules/`](../src/pypassant/modules/). It
looks at the position and suggests moves. The engine picks up every file in that folder
on its own: there is nothing to register.

The swarm writes this repository's rulebook, but a hand-written rule that wins games is
welcome: [CONTRIBUTING.md](../CONTRIBUTING.md#the-rule-checklist) has the checklist it
must pass. Or keep your rules in your own fork.

## A complete rule

```python
"""When we are well ahead, trade pieces: an ending with less on the board is easier to win."""

import chess

from pypassant.runtime.protocol import Proposal

LANE = "positional"


def propose(view):
    us = view.turn
    if view.material(us) - view.material(not us) < 300:  # less than a piece ahead
        return
    for move in view.legal_moves:
        mover = view.piece_type_at(move.from_square)
        target = view.piece_type_at(move.to_square)
        if mover != chess.PAWN and target == mover and view.see(move) >= 0:
            name = chess.piece_name(target)
            yield Proposal(move, 30, f"{view.san(move)} trades {name}s while we are ahead")
```

Save it as `src/pypassant/modules/trade_when_ahead.py` and it is part of the engine.
`pypassant explain "<FEN>"` and the board's "Why this move" panel show it at work.

- **`propose(view)`** gets a read-only view of the position and yields `Proposal`s. It
  may yield nothing.
- **`Proposal(move, priority, reason)`**: a legal move, how much the idea is worth, and
  a reason in plain English. Name the move in the reason (`view.san(move)`): it is
  what people read next to every move the engine plays.
- **`LANE`** is optional: it tells the swarm which agent looks after the file.

## How your priority is used

The [arbiter](../src/pypassant/modules/arbiter.py) collects every proposal and scores
each one. The swarm wrote it, like the rules, so read it for the details. In short:

> score = the rule's priority − the most material the opponent can then win from one of
> our other pieces (forks included) + a few points for piece placement, room to move and
> a new threat

Checkmate is never penalised, and the highest score is played. You don't need to check
whether your move hangs another piece: the arbiter subtracts that. If no rule suggests
anything, the engine plays a random legal move. Pick a priority by comparing with the
rules already there:

| Rule | Priority | Idea |
| ---- | -------- | ---- |
| `tactics_win` | 10,000 | checkmate now |
| `tactics_win` | 1,000 + what it wins | a capture that wins material after all the trades |
| `defense_mate` | 3,000 | stop the opponent's mate in one |
| `mate_guard` | 2,900 + material | a move that doesn't allow a mate in one, when others do |
| `passed_pawns` | 800 / from 60 | promote a pawn / push a safe passed pawn |
| `development` | 50 to 25 | castle, knights out, pawns to the centre, bishops out |
| `activity` | up to 40 | a rook to an open file, a piece to more squares |
| `defense_hanging` | the material kept / 1 to 20 | save a piece / a quiet move that leaves nothing hanging |

A pawn is worth 100, so a priority of 30 says "worth about a third of a pawn".

## What a rule may look at

Everything comes from the `view`. Rules may look **one move ahead**, at the position
after one of their own moves (`view.after(move)`), but never at the opponent's reply:
on that position, `legal_moves` and `after()` raise `LookaheadError`.

| Ask | Methods |
| --- | ------- |
| Whose move, which moves | `turn`, `legal_moves`, `san(move)`, `fullmove_number`, `moves_played()` |
| Pieces | `piece_at(sq)`, `piece_type_at(sq)`, `color_at(sq)`, `pieces(type, color)`, `piece_map()`, `king(color)`, `occupied_by(color)` |
| Attacks | `attackers(color, sq)`, `attacks(sq)`, `is_attacked_by(color, sq)`, `is_pinned(color, sq)` |
| Trades | `see(move)` (material after the trades on that square), `exchange_value(sq, by)` |
| The move itself | `is_capture`, `is_en_passant`, `is_castling`, `gives_check` |
| Game state | `is_check`, `is_checkmate`, `is_stalemate`, `is_insufficient_material`, `is_repetition(n)`, `halfmove_clock` |
| Material | `material(color)` |
| One move ahead | `after(move)`: the same questions about the position after your move |

Shared helpers live in files that start with `_`, such as
[`_common.py`](../src/pypassant/modules/_common.py) (they are not rules), and data tables
in [`src/pypassant/knowledge/`](../src/pypassant/knowledge/).

## What a rule may not do

[`tests/test_rules.py`](../tests/test_rules.py) checks every rule file. It may not:

- build its own `chess.Board` or push and pop moves (that would be a search);
- import engines, files, the network, `os`, `subprocess` and the like;
- touch private attributes of the runtime (anything starting with `_`).

Data tables are fine, if they are plain Python in the repo. Learned weights are not.
A rule also has 0.25 seconds per move; if it takes longer, its proposals are dropped for
that move. The tests ask for half that, so a slower machine never drops it.

## Check it

```bash
make test     # legal moves, the rules lint, determinism, speed, tactics, everything
make sprt     # does your working tree beat main? A few minutes on 8 cores.
make regress  # what CI checks: a smoke test, then a match and the puzzles against main
```

`make sprt` plays game pairs against `main` (the same opening twice, colors swapped)
until a sequential probability ratio test decides. `H1 (accept)` means your change is
stronger with 95% confidence: keep it. `H0 (reject)` means it isn't, which happens to
most ideas. Chess programmers have long found that intuition is
a poor guide to what wins games.

## Your own engine

A fork can replace the whole rulebook: delete the rules you don't want, keep
`arbiter.py` or write your own, and the rest of the project (the board, the referee, the
swarm) works with it unchanged. With no `arbiter.py` the engine plays the
highest-priority proposal, and with no rules at all it plays random legal moves: that is
where the swarm's zero line started.
