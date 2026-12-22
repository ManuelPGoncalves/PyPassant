import subprocess
import sys

import chess
import pytest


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


FEN = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


def reply_after_moves() -> tuple[chess.Board, chess.Move]:
    lines = run_uci(f"position fen {FEN} moves g1f1 g8h8\ngo\nquit\n")
    board = chess.Board(FEN)
    board.push_uci("g1f1")
    board.push_uci("g8h8")
    return board, chess.Move.from_uci(lines[-1].split()[1])


def test_uci_position_fen_with_moves():
    board, move = reply_after_moves()
    assert move in board.legal_moves  # the moves after the FEN were played first


@pytest.mark.seeded
def test_uci_finds_the_mate_after_the_moves():
    board, move = reply_after_moves()
    board.push(move)
    assert board.is_checkmate()


def test_uci_game_over_position():
    mated = "R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1"
    lines = run_uci(f"position fen {mated}\ngo\nquit\n")
    assert lines[-1] == "bestmove 0000"
