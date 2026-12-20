import subprocess
import sys

import chess


def run_uci(commands: str) -> list[str]:
    out = subprocess.run(
        [sys.executable, "-m", "pypassant"],
        input=commands,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return out.stdout.splitlines()


def test_uci_handshake_and_move():
    lines = run_uci(
        "uci\nisready\nucinewgame\nposition startpos moves e2e4\ngo movetime 500\nquit\n"
    )
    assert "uciok" in lines
    assert "readyok" in lines
    assert any(line.startswith("info string chosen-by ") for line in lines)
    best = [line for line in lines if line.startswith("bestmove ")]
    assert len(best) == 1
    board = chess.Board()
    board.push_uci("e2e4")
    assert chess.Move.from_uci(best[0].split()[1]) in board.legal_moves


def test_uci_position_fen_with_moves():
    fen = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
    lines = run_uci(f"position fen {fen} moves g1f1 g8h8\ngo\nquit\n")
    board = chess.Board(fen)
    board.push_uci("g1f1")
    board.push_uci("g8h8")
    move = chess.Move.from_uci(lines[-1].split()[1])
    board.push(move)
    assert board.is_checkmate()


def test_uci_game_over_position():
    mated = "R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1"
    lines = run_uci(f"position fen {mated}\ngo\nquit\n")
    assert lines[-1] == "bestmove 0000"
