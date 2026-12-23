"""The browser board (`pypassant board`): game logic and the local server."""

from __future__ import annotations

import http.client
import json
import threading

import chess
import pytest

from pypassant.board.game import Game, GameError, rule_source, rulebook_stats
from pypassant.board.server import make_server, page
from pypassant.runtime.loader import discover


def test_new_game_as_white_waits_for_you():
    game = Game("white")
    (state,) = game.new("white")
    assert state["you"] == "white" and state["turn"] == "white"
    assert len(state["legal"]) == 20
    assert state["moves"] == [] and state["why"] is None
    assert not state["can_undo"] and not state["over"]


@pytest.mark.seeded
def test_new_game_as_black_starts_with_pypassants_move():
    game = Game("black")
    start, reply = game.new("black")
    assert start["moves"] == [] and start["legal"] == []
    assert len(reply["moves"]) == 1 and reply["moves"][0]["by"] == "pypassant"
    assert reply["why"]["module"] and reply["why"]["ranking"]
    assert len(reply["legal"]) == 20
    assert not reply["can_undo"]  # pypassant's first move can't be taken back alone


@pytest.mark.seeded
def test_a_move_gets_a_reply_with_its_reasons():
    game = Game("white")
    yours, reply = game.move("e4")
    assert yours["last"] == "e2e4" and yours["legal"] == []
    assert [m["by"] for m in reply["moves"]] == ["you", "pypassant"]
    why = reply["why"]
    assert why["uci"] == reply["last"]
    assert why["san"] == reply["moves"][1]["san"]
    top = why["ranking"][0]
    assert set(top) == {"uci", "san", "module", "reason", "priority", "note", "score"}
    assert reply["start_fen"] == chess.STARTING_FEN
    assert chess.Move.from_uci(top["uci"]) in chess.Board(yours["fen"]).legal_moves


def test_moves_in_uci_and_san_and_illegal_ones():
    game = Game("white")
    game.move("g1f3")
    game.move("d4" if "d2d4" in game.state()["legal"] else game.state()["legal"][0])
    with pytest.raises(GameError):
        game.move("Ke5")
    with pytest.raises(GameError):
        game.move("")


def test_undo_takes_back_your_move_and_the_reply():
    game = Game("white")
    game.move("e4")
    (state,) = game.undo()
    assert state["moves"] == [] and state["fen"] == chess.STARTING_FEN
    with pytest.raises(GameError):
        game.undo()


@pytest.mark.seeded
def test_hint_ranks_your_moves():
    game = Game("white")
    ranking = game.hint()["ranking"]
    assert ranking and all(
        chess.Move.from_uci(r["uci"]) in chess.Board().legal_moves for r in ranking
    )


def test_promotion_and_checkmate_end_the_game():
    # a7a8q promotes with mate: the white king on g6 boxes in the black king on h8.
    game = Game("white", start_fen="7k/P7/6K1/8/8/8/8/8 w - - 0 1")
    assert "a7a8q" in game.state()["legal"]
    states = game.move("a7a8q")
    assert len(states) == 1  # no reply after mate
    final = states[0]
    assert final["over"] and final["result"] == "1-0"
    assert final["message"] == "Checkmate. You win."
    assert final["legal"] == [] and final["can_undo"]
    assert '[Result "1-0"]' in final["pgn"] and '[White "You"]' in final["pgn"]
    with pytest.raises(GameError):
        game.move("Kh6")
    (back,) = game.undo()
    assert not back["over"] and back["moves"] == []


def test_bad_start_positions_are_refused():
    with pytest.raises(GameError):
        Game("white", start_fen="not a fen")
    with pytest.raises(GameError):
        Game("white", start_fen="8/8/8/8/8/8/8/8 w - - 0 1")  # no kings
    with pytest.raises(GameError):
        Game("purple")


@pytest.mark.seeded
def test_rule_source_reads_rulebook_files_only():
    stats = rulebook_stats()
    assert stats["rules"] >= 1 and stats["ifs"] >= 1 and "arbiter" in stats["files"]
    name = discover()[0][0].name  # any rule in the rulebook
    rule = rule_source(name)
    assert rule["path"] == f"src/pypassant/modules/{name}.py"
    assert "def propose" in rule["source"] and rule["ifs"] >= 1
    for name in ("../runtime/engine", "/etc/passwd", "__init__", "", "nope"):
        with pytest.raises(GameError):
            rule_source(name)


def test_page_has_the_pieces_inlined():
    html = page().decode()
    assert "/*PIECES*/" not in html and "__ICON__" not in html
    assert html.count("data:image/svg+xml;base64,") == 13  # 12 pieces and the icon


@pytest.fixture
def server():
    srv = make_server(Game("white"), port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def _request(port, method, path, body=None, host=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": host or f"127.0.0.1:{port}", "Content-Type": "application/json"}
    conn.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
    res = conn.getresponse()
    data = res.read()
    conn.close()
    return res.status, data


@pytest.mark.seeded
def test_server_plays_a_game(server):
    status, html = _request(server, "GET", "/")
    assert status == 200 and b"PyPassant" in html

    status, data = _request(server, "GET", "/api/state")
    assert status == 200 and json.loads(data)["states"][0]["you"] == "white"

    status, data = _request(server, "POST", "/api/move", {"move": "e2e4"})
    states = json.loads(data)["states"]
    assert status == 200 and len(states) == 2 and states[1]["why"]

    status, data = _request(server, "POST", "/api/hint", {})
    assert status == 200 and json.loads(data)["ranking"]

    status, data = _request(server, "POST", "/api/undo", {})
    assert status == 200 and json.loads(data)["states"][0]["moves"] == []

    name = discover()[0][0].name
    status, data = _request(server, "GET", f"/api/rule?name={name}")
    assert status == 200 and json.loads(data)["name"] == name
    assert _request(server, "GET", "/api/rule?name=..%2Fruntime%2Fengine")[0] == 404

    status, data = _request(server, "POST", "/api/new", {"color": "black"})
    assert status == 200 and len(json.loads(data)["states"]) == 2


def test_server_rejects_bad_requests(server):
    status, data = _request(server, "POST", "/api/move", {"move": "e2e5"})
    assert status == 400 and "isn't a legal move" in json.loads(data)["error"]
    assert _request(server, "POST", "/api/move", [1, 2])[0] == 400
    assert _request(server, "POST", "/api/nope", {})[0] == 404
    assert _request(server, "GET", "/etc/passwd")[0] == 404
    # Another site's page, pointed at this port by DNS rebinding, is refused.
    assert _request(server, "GET", "/api/state", host=f"evil.example:{server}")[0] == 403
