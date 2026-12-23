import chess
import pytest

from pypassant.play import parse_move, play, render


def scripted(lines):
    it = iter(lines)

    def input_fn(prompt):
        return next(it)

    return input_fn


def test_parse_move_accepts_san_and_uci():
    board = chess.Board()
    assert parse_move(board, "e4") == chess.Move.from_uci("e2e4")
    assert parse_move(board, "g1f3") == chess.Move.from_uci("g1f3")
    assert parse_move(board, "e5") is None


def test_render_marks_the_last_move():
    board = chess.Board()
    board.push_uci("e2e4")
    text = render(board, white_bottom=True, ascii_only=True)
    assert "[P]" in text
    assert "[.]" in text or "[:]" in text


@pytest.mark.seeded
def test_a_short_game_with_commands():
    # White to move can mate in one (Scholar's mate); try commands first.
    fen = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
    output = []
    result = play(
        chess.WHITE,
        fen=fen,
        ascii_only=True,
        input_fn=scripted(["help", "hint", "nonsense", "moves", "Qxf7#"]),
        out=output.append,
    )
    text = "\n".join(output)
    assert result == "1-0"
    assert "You win by checkmate" in text
    hint = text.split("would consider, in your place:")[1].splitlines()[1]
    assert "Qxf7#" in hint  # the hint's best idea is the mate
    assert "isn't a legal move" in text


def test_engine_replies_and_undo_works():
    output = []
    result = play(
        chess.BLACK,
        ascii_only=True,
        input_fn=scripted(["why", "undo", "e5", "undo", "quit"]),
        out=output.append,
    )
    text = "\n".join(output)
    assert result == "*"
    assert "PyPassant plays" in text
    assert "why PyPassant played" in text
