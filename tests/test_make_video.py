import urllib.error
import urllib.request

import pytest

import make_video


@pytest.fixture(scope="module")
def address():
    server, address = make_video.serve(b'{"duration": 1}')
    yield address
    server.shutdown()


def get(url):
    with urllib.request.urlopen(url) as reply:
        return reply.headers["Content-Type"], reply.read()


def test_serves_the_page_and_its_parts(address):
    assert get(address + "/")[1].startswith(b"<!doctype html>")
    assert get(address + "/video.js")[0].startswith("text/javascript")
    assert get(address + "/video.css")[0].startswith("text/css")


def test_serves_the_review_it_was_given(address):
    assert get(address + "/review.json") == ("application/json", b'{"duration": 1}')


def test_serves_the_pieces(address):
    kind, body = get(address + "/pieces/bq.svg")
    assert kind == "image/svg+xml" and body.startswith(b"<svg")


def test_nothing_else_is_served(address):
    with pytest.raises(urllib.error.HTTPError) as error:
        get(address + "/../.env")
    assert error.value.code == 404


def test_the_video_plays_anywhere():
    command = make_video.ffmpeg_command(make_video.MEDIA / "game.mp4", 30)
    assert command[:2] == ["ffmpeg", "-y"]
    for setting in (["-c:v", "libx264"], ["-pix_fmt", "yuv420p"], ["-framerate", "30"], ["-movflags", "+faststart"]):
        assert any(command[i:i + 2] == setting for i in range(len(command)))
    assert command[-1].endswith("game.mp4")


def test_a_game_must_be_reviewed_first(tmp_path, monkeypatch):
    monkeypatch.setattr(make_video, "REVIEWS", tmp_path)
    with pytest.raises(SystemExit, match="python review.py game-1"):
        make_video.main(["game-1"])
