# Writing a rule

A rule is one Python file in [`src/pypassant/modules/`](../src/pypassant/modules/). It
looks at the position and suggests moves. The engine picks up every file in that folder
on its own: there is nothing to register.

This guide is for your own fork. The rulebook in this repository is written only by the
swarm, so hand-written rules are not merged here (see [CONTRIBUTING.md](../CONTRIBUTING.md)).

## A complete rule

```python
"""A rook on the seventh rank attacks the pawns that haven't moved yet."""

import chess

from pypassant.modules._helpers import relative_rank
from pypassant.runtime.protocol import Proposal

LANE = "positional"


def propose(view):
    us = view.turn
    for move in view.legal_moves:
        if view.piece_type_at(move.from_square) != chess.ROOK:
            continue
        if relative_rank(move.to_square, us) == 6 and relative_rank(move.from_square, us) != 6:
            yield Proposal(move, 8, f"{view.san(move)} puts a rook on the seventh rank")
```

Save it as `src/pypassant/modules/rook_on_seventh.py` and it is part of the engine.
`pypassant explain "<FEN>"` and the board's "Why this move" panel show it at work.

- **`propose(view)`** gets a read-only view of the position and yields `Proposal`s. It
  may yield nothing.
- **`Proposal(move, priority, reason)`**: a legal move, how much the idea is worth, and
  a reason in plain English. Start the reason with the move (`view.san(move)`): it is
  what people read next to every move the engine plays.
- **`LANE`** is optional: it tells the swarm which agent looks after the file.

## How your priority is used

The [arbiter](../src/pypassant/modules/arbiter.py) collects every proposal and scores
each move:

> score = the rule's priority + material it captures − material it leaves hanging
> \+ the priorities of other rules that suggest the same move

Checkmate beats everything, and the highest score is played. You don't need to check
whether your move hangs a piece: the arbiter subtracts that. Pick a priority by comparing
with the rules already there:

| Rule | Priority | Idea |
| ---- | -------- | ---- |
| `mate_in_one` | 1000 | checkmate now |
| `develop_and_castle` | 45 / 30 / 25 | castle / develop a knight / develop a bishop |
| `win_material` | 20 | a capture that wins material after all the trades |
| `piece_activity` | up to 10 | a piece reaches more squares |
| `safe_fallback` | 0 | every legal move, so there is always something to play |

A pawn is worth 100, so a priority of 8 says "worth a little under a tenth of a pawn".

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

Shared helpers live in [`_helpers.py`](../src/pypassant/modules/_helpers.py) (files that
start with `_` are not rules), and data tables in
[`src/pypassant/knowledge/`](../src/pypassant/knowledge/).

## What a rule may not do

[`tests/test_rules.py`](../tests/test_rules.py) checks every rule file. It may not:

- build its own `chess.Board` or push and pop moves (that would be a search);
- import engines, files, the network, `os`, `subprocess` and the like;
- touch private attributes of the runtime (anything starting with `_`).

Data tables are fine, if they are plain Python in the repo. Learned weights are not.
A rule also has 0.25 seconds per move; if it takes longer, its proposals are dropped for
that move.

## Check it

```bash
make test    # legal moves on random positions, the rules lint, tactics, everything
make sprt    # does your working tree beat main? A few minutes on 8 cores.
```

`make sprt` plays game pairs against `main` (the same opening twice, colors swapped)
until a sequential probability ratio test decides. `H1 (accept)` means your change is
stronger with 95% confidence: keep it. `H0 (reject)` means it isn't, which happens to
most ideas. Chess programmers have long found that intuition is
a poor guide to what wins games.

## Your own engine

A fork can replace the whole rulebook: delete the rules you don't want, keep
`arbiter.py` and `safe_fallback.py` (or write your own arbiter), and the rest of the
project (the board, the referee, the swarm) works with it unchanged.
