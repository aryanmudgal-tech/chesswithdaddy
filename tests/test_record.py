import io

import chess
import chess.pgn

from chessmatch.record import Move, Record, latest, load

NAMES = {"white": "Fable 5.2", "black": "Astra 6.3"}


def make_record(*sans, **extra):
    record = Record("game-1", "2026-12-17T15:00:00", "fable", "astra", 100.0, **extra)
    board = chess.Board()
    for san in sans:
        side = "white" if board.turn else "black"
        move = board.push_san(san)
        record.moves.append(Move(side, san, move.uci(), board.fen(), f"About {san}", f"Plan {san}", "", 1, 0.5, 10))
    return record


def test_a_saved_game_loads_back_the_same(tmp_path):
    record = make_record("e4", "e5", bad_tries=[{"move": "Ke3", "problem": "no"}])
    record.save(NAMES, tmp_path)
    assert load("game-1", tmp_path) == record


def test_saving_leaves_no_temporary_files(tmp_path):
    make_record("e4").save(NAMES, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["game-1.json", "game-1.pgn"]


def test_the_pgn_can_be_read_by_other_chess_programs():
    record = make_record("e4", "e5", "Nf3")
    record.moves[0].comment = "Control {the} centre"
    game = chess.pgn.read_game(io.StringIO(record.pgn(NAMES)))
    assert not game.errors
    assert game.headers["White"] == "Fable 5.2"
    assert [m.uci() for m in game.mainline_moves()] == ["e2e4", "e7e5", "g1f3"]


def test_each_player_gets_back_only_its_own_plan():
    record = make_record("e4", "e5", "Nf3")
    assert record.last_plan("white") == "Plan Nf3"
    assert record.last_plan("black") == "Plan e5"
    assert make_record().last_plan("white") == ""


def test_latest_can_skip_finished_games(tmp_path):
    make_record("e4", status="finished").save(NAMES, tmp_path)
    assert latest(tmp_path) == "game-1"
    assert latest(tmp_path, unfinished=True) is None
