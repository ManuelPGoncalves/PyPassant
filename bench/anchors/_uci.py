"""Minimal UCI loop shared by the anchor players."""

import sys

import chess


def run(name: str, choose) -> None:
    board = chess.Board()
    for raw in sys.stdin:
        tokens = raw.split()
        if not tokens:
            continue
        cmd = tokens[0]
        if cmd == "uci":
            print(f"id name {name}\nid author pypassant bench\nuciok", flush=True)
        elif cmd == "isready":
            print("readyok", flush=True)
        elif cmd == "ucinewgame":
            board = chess.Board()
        elif cmd == "position":
            args = tokens[1:]
            if args[0] == "startpos":
                board, rest = chess.Board(), args[1:]
            else:
                idx = args.index("moves") if "moves" in args else len(args)
                board, rest = chess.Board(" ".join(args[1:idx])), args[idx:]
            for uci in rest[1:]:
                board.push_uci(uci)
        elif cmd == "go":
            moves = list(board.legal_moves)
            move = choose(board, moves) if moves else None
            print(f"bestmove {move.uci() if move else '0000'}", flush=True)
        elif cmd == "quit":
            return
