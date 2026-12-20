"""The judge must be right: statistics, openings, and game adjudication."""

import sys
from pathlib import Path

import chess
import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import referee  # noqa: E402
from sprt import elo_from_score, expected_score, stats  # noqa: E402


def test_elo_round_trip():
    for elo in (-300, -50, 0, 10, 200):
        assert elo_from_score(expected_score(elo)) == pytest.approx(elo)
    assert elo_from_score(1.0) is None


def test_even_match_has_zero_elo_and_no_decision():
    s = stats([10, 20, 40, 20, 10])
    assert s["score"] == pytest.approx(0.5)
    assert s["elo"] == pytest.approx(0.0)
    assert s["sprt"] == "running"


def test_sprt_accepts_a_clearly_better_engine():
    s = stats([5, 40, 200, 120, 60], elo0=0, elo1=10)
    assert s["elo"] > 10
    assert s["sprt"] == "H1 (accept)"


def test_sprt_rejects_a_worse_engine():
    s = stats([60, 120, 200, 40, 5], elo0=0, elo1=10)
    assert s["sprt"] == "H0 (reject)"


def test_perfect_score_has_unbounded_elo():
    s = stats([0, 0, 0, 0, 30])
    assert s["elo"] is None
    assert s["sprt"] == "H1 (accept)"


@pytest.mark.parametrize("name, minimum", [("curated.txt", 30), ("balanced.txt", 5000)])
def test_bench_openings_are_legal_and_unique(name, minimum):
    lines = referee.load_openings(BENCH / "openings" / name)
    assert len(lines) >= minimum
    seen = set()
    for line in lines:
        board = chess.Board()
        referee.apply_opening(board, line)
        assert not board.is_game_over()
        seen.add(board.epd())
    assert len(seen) == len(lines)


def test_identical_results_do_not_decide_early():
    # Every pair drawn 1-1 (what identical deterministic engines produce):
    # a handful of pairs must not be enough to decide anything.
    assert stats([0, 0, 5, 0, 0])["sprt"] == "running"


def test_referee_plays_a_pair_against_an_anchor():
    cfg = {"movetime": 0.01, "max_move_time": 5.0, "max_plies": 80}
    try:
        pair = referee.play_pair(
            {"index": 0, "e1": "pypassant", "e2": "random", "opening": ["e4", "e5"], "cfg": cfg}
        )
    finally:
        referee.close_engines()
    assert len(pair["games"]) == 2
    assert pair["pair_score"] in (0, 0.5, 1, 1.5, 2)
    assert not any(g["forfeit"] for g in pair["games"])
    assert "chosen-by" in pair["games"][0]["pgn"]
