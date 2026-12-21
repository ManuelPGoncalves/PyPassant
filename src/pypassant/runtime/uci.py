"""UCI front end, plus `pypassant explain <FEN>` for humans.

Every move is reported with the rule that chose it::

    info string chosen-by mate_in_one: Qxf7# is checkmate
    bestmove h5f7
"""

from __future__ import annotations

import sys

import chess

from pypassant import __version__
from pypassant.runtime.engine import Engine


def _out(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _parse_position(tokens: list[str]) -> chess.Board | None:
    """Parse the arguments of a UCI `position` command."""
    if not tokens:
        return None
    if tokens[0] == "startpos":
        board = chess.Board()
        rest = tokens[1:]
    elif tokens[0] == "fen":
        if "moves" in tokens:
            idx = tokens.index("moves")
            fen, rest = " ".join(tokens[1:idx]), tokens[idx:]
        else:
            fen, rest = " ".join(tokens[1:]), []
        board = chess.Board(fen)
    else:
        return None
    if rest and rest[0] == "moves":
        for uci in rest[1:]:
            board.push_uci(uci)
    return board


def uci_loop(stdin=None) -> None:
    stdin = stdin or sys.stdin
    engine: Engine | None = None
    board = chess.Board()
    for raw in stdin:
        tokens = raw.strip().split()
        if not tokens:
            continue
        cmd, args = tokens[0], tokens[1:]
        if cmd == "uci":
            _out(f"id name pypassant {__version__}")
            _out("id author pypassant contributors")
            _out("uciok")
        elif cmd == "isready":
            if engine is None:
                engine = Engine()
            _out("readyok")
        elif cmd == "ucinewgame":
            board = chess.Board()
        elif cmd == "position":
            try:
                parsed = _parse_position(args)
            except ValueError as exc:
                _out(f"info string error: bad position ({exc})")
                continue
            if parsed is not None:
                board = parsed
        elif cmd == "go":
            if engine is None:
                engine = Engine()
            if board.is_game_over():
                _out("bestmove 0000")
                continue
            decision = engine.choose(board)
            ms = int(decision.elapsed * 1000)
            _out(f"info depth 1 nodes {len(decision.proposals)} time {ms}")
            _out("info string " + decision.explanation())
            _out(f"bestmove {decision.move.uci()}")
        elif cmd == "quit":
            return
        # stop, ponderhit, setoption, debug, register: nothing to do. Moves are instant.


def explain(fen: str, top: int = 12) -> None:
    """Print the arbiter's ranking of every proposed move in a position."""
    board = chess.Board(fen)
    engine = Engine()
    decision = engine.choose(board)
    print(board)
    print()
    print(f"{'score':>8}  {'move':<8} {'module':<20} reason")
    for line in engine.rank(board)[:top]:
        p = line.proposal
        note = f"  [{line.note}]" if line.note else ""
        san = board.san(p.move)
        print(f"{line.score:>8.0f}  {san:<8} {p.module:<20} {p.reason}{note}")
    print()
    print(f"plays {board.san(decision.move)} ({decision.explanation()})")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "play":
        from pypassant.play import main as play_main

        play_main(argv[1:])
        return
    if argv and argv[0] == "board":
        from pypassant.board.server import main as board_main

        board_main(argv[1:])
        return
    if argv and argv[0] == "explain":
        if len(argv) < 2:
            sys.exit('usage: pypassant explain "<FEN>"')
        explain(" ".join(argv[1:]))
        return
    if argv and argv[0] in ("-V", "--version"):
        print(f"pypassant {__version__}")
        return
    uci_loop()


if __name__ == "__main__":
    main()
