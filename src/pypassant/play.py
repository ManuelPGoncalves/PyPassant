"""Play PyPassant in the terminal: `pypassant play`.

Type moves in SAN (e4, Nf3, O-O, exd5, e8=Q) or UCI (e2e4). After each of its
moves the engine says which rule chose it. Type `help` for commands.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections.abc import Callable

import chess
import chess.pgn

from pypassant.runtime.engine import Engine

HELP = """\
commands:
  <move>   your move, in SAN (Nf3, exd5, O-O, e8=Q) or UCI (g1f3)
  moves    list your legal moves
  hint     what PyPassant would play in your place, and why
  why      the full ranking behind PyPassant's last move
  undo     take back your last move (and PyPassant's reply)
  flip     turn the board around
  fen      print the position as FEN
  pgn      print the game so far
  resign   give up
  quit     leave
"""


def render(board: chess.Board, *, white_bottom: bool, ascii_only: bool) -> str:
    last = board.peek() if board.move_stack else None
    marked = {last.from_square, last.to_square} if last else set()
    ranks = range(7, -1, -1) if white_bottom else range(8)
    files = range(8) if white_bottom else range(7, -1, -1)
    lines = []
    for rank in ranks:
        cells = []
        for file in files:
            square = chess.square(file, rank)
            piece = board.piece_at(square)
            if piece is None:
                glyph = "." if (file + rank) % 2 else ":" if ascii_only else "·"
            else:
                glyph = piece.symbol() if ascii_only else piece.unicode_symbol(invert_color=True)
            cells.append(f"[{glyph}]" if square in marked else f" {glyph} ")
        lines.append(f" {rank + 1} {''.join(cells)}")
    labels = "".join(f" {chess.FILE_NAMES[f]} " for f in files)
    lines.append(f"   {labels}")
    return "\n".join(lines)


def parse_move(board: chess.Board, text: str) -> chess.Move | None:
    text = text.strip()
    try:
        move = chess.Move.from_uci(text.lower())
        if move in board.legal_moves:
            return move
    except ValueError:
        pass
    try:
        return board.parse_san(text)
    except ValueError:
        return None


def describe_ranking(engine: Engine, board: chess.Board, top: int = 5) -> str:
    lines = []
    for line in engine.rank(board)[:top]:
        p = line.proposal
        note = f"  [{line.note}]" if line.note else ""
        lines.append(
            f"  {line.score:>8.0f}  {board.san(p.move):<8} {p.module:<20} {p.reason}{note}"
        )
    return "\n".join(lines)


def play(
    color: chess.Color,
    *,
    fen: str | None = None,
    ascii_only: bool = False,
    input_fn: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> str:
    """Run one game. Returns the result string ("1-0", "0-1", "1/2-1/2" or "*")."""
    engine = Engine()
    board = chess.Board(fen) if fen else chess.Board()
    white_bottom = color == chess.WHITE
    last_reply: tuple[chess.Board, chess.Move] | None = None

    def show() -> None:
        out("")
        out(render(board, white_bottom=white_bottom, ascii_only=ascii_only))

    out(f"You are {'white' if color == chess.WHITE else 'black'}. Type `help` for commands.")
    show()
    while not board.is_game_over(claim_draw=True):
        if board.turn != color:
            before = board.copy()
            decision = engine.choose(board)
            san = board.san(decision.move)
            board.push(decision.move)
            last_reply = (before, decision.move)
            out(f"\nPyPassant plays {san}   ({decision.module}: {decision.reason})")
            show()
            continue

        try:
            text = input_fn("\nyour move> ").strip()
        except (EOFError, KeyboardInterrupt):
            out("\nbye")
            return "*"
        command = text.lower()
        if not command:
            continue
        if command in ("quit", "exit"):
            return "*"
        if command == "help":
            out(HELP)
        elif command == "moves":
            out(" ".join(sorted(board.san(m) for m in board.legal_moves)))
        elif command == "hint":
            out("PyPassant would consider, in your place:")
            out(describe_ranking(engine, board, top=3))
        elif command == "why":
            if last_reply is None:
                out("PyPassant hasn't moved yet.")
            else:
                before, move = last_reply
                out(f"why PyPassant played {before.san(move)}:")
                out(describe_ranking(engine, before))
        elif command == "undo":
            if len(board.move_stack) >= 2:
                board.pop()
                board.pop()
                last_reply = None
                show()
            else:
                out("nothing to undo.")
        elif command == "flip":
            white_bottom = not white_bottom
            show()
        elif command == "fen":
            out(board.fen())
        elif command == "pgn":
            out(str(chess.pgn.Game.from_board(board)))
        elif command == "resign":
            result = "0-1" if color == chess.WHITE else "1-0"
            out(f"You resign. {result}")
            return result
        else:
            move = parse_move(board, text)
            if move is None:
                out(f"`{text}` isn't a legal move here. Type `moves` to list them.")
                continue
            board.push(move)
            show()

    outcome = board.outcome(claim_draw=True)
    result = outcome.result() if outcome else "*"
    reason = outcome.termination.name.replace("_", " ").lower() if outcome else ""
    if outcome and outcome.winner is None:
        out(f"\nDraw ({reason}). {result}")
    elif outcome:
        winner = "You win" if outcome.winner == color else "PyPassant wins"
        out(f"\n{winner} by {reason}. {result}")
    return result


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="pypassant play", description=__doc__)
    p.add_argument("--color", choices=["white", "black", "random"], default="white")
    p.add_argument("--fen", help="start from this position instead of the initial one")
    p.add_argument("--ascii", action="store_true", help="letters instead of chess symbols")
    args = p.parse_args(argv)
    color_name = random.choice(["white", "black"]) if args.color == "random" else args.color
    try:
        play(
            chess.WHITE if color_name == "white" else chess.BLACK,
            fen=args.fen,
            ascii_only=args.ascii,
        )
    except KeyboardInterrupt:
        print("\nbye")
        sys.exit(0)
