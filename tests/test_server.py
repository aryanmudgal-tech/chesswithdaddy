import json
import urllib.error
import urllib.request

import pytest

from chessmatch.match import Match
from chessmatch.players.practice import PracticePlayer
from chessmatch.record import Record
from chessmatch.server import serve


@pytest.fixture(scope="module")
def address(tmp_path_factory):
    record = Record("g", "2026-12-17T15:00:00", "practice", "practice", 1.0)
    players = {"white": PracticePlayer(0, seed=1), "black": PracticePlayer(0, seed=2)}
    match = Match(record, players, tmp_path_factory.mktemp("games"))
    match.run()
    return serve(match, port=0)


def get(url):
    with urllib.request.urlopen(url) as reply:
        return reply.headers["Content-Type"], reply.read()


def test_serves_the_game(address):
    everything = json.loads(get(address + "/api/state")[1])
    assert everything["status"] == "finished"
    total = len(everything["moves"])
    assert total > 2
    assert len(json.loads(get(f"{address}/api/state?since={total - 1}")[1])["moves"]) == 1
    assert len(json.loads(get(f"{address}/api/state?since=-5")[1])["moves"]) == total


@pytest.mark.parametrize("piece", ["P", "K", "bp", "bk"])
def test_serves_the_pieces(address, piece):
    kind, body = get(f"{address}/pieces/{piece}.svg")
    assert kind == "image/svg+xml"
    assert body.startswith(b"<svg")


@pytest.mark.parametrize("path", ["/.env", "/../.env", "/..%2f.env", "/api", "/play.py"])
def test_serves_nothing_else(address, path):
    with pytest.raises(urllib.error.HTTPError) as caught:
        get(address + path)
    assert caught.value.code == 404
