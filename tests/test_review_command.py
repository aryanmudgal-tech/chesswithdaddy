import chess
import pytest

import review as review_command
from chessmatch.record import Move, Record


def make_record(sans, bad=None):
    record = Record("game-1", "2026-12-17T15:00:00", "fable", "astra", 100.0, status="finished")
    board = chess.Board()
    for ply, san in enumerate(sans):
        side = "white" if board.turn else "black"
        move = board.push_san(san)
        tries = [{"move": bad[ply], "problem": "not legal"}] if bad and ply in bad else []
        record.moves.append(Move(side, san, move.uci(), board.fen(), "", "", "", 1, 0.5, 10, tries))
    return record


def grades_for(sans, best):
    return {"moves": [{"san": s, "best": b, "chance_before": 50, "chance_after": 50} for s, b in zip(sans, best)]}


def test_the_second_choice_is_only_checked_where_it_can_make_a_great_move():
    sans = ["e4", "e5", "Nf3", "Nc6"]
    asked = []

    def two_lines(board):
        asked.append(board.ply())
        return 300, 0  # the second choice is a lot worse

    gaps = review_command.second_gaps(make_record(sans), grades_for(sans, ["e4", "e5", "Nf3", "d6"]), 2, two_lines)
    assert asked == [2]  # not the book plies, and not 3...Nc6, which wasn't the top move
    assert gaps == {2: pytest.approx(25.1, abs=0.1)}


def test_each_rejected_move_gets_a_ghost():
    record = make_record(["e4", "e5", "Nf3"], bad={2: "Nd2"})
    ghosts = review_command.ghosts_for(record)
    assert list(ghosts) == [2]
    assert ghosts[2]["from"] == "b1" and ghosts[2]["reason"] == "your own pawn is on d2"


def test_a_game_must_be_graded_first(tmp_path):
    with pytest.raises(SystemExit, match="python grade.py game-1"):
        review_command.load_grades("game-1", tmp_path)


def test_the_game_must_be_named():
    with pytest.raises(SystemExit):
        review_command.read_options([])


def test_second_choice_gaps_are_saved_and_reused(tmp_path, monkeypatch):
    sans = ["e4", "e5"]
    record, grades = make_record(sans), grades_for(sans, ["e4", "d5"])
    options = review_command.read_options(["game-1", "--depth", "12"])
    monkeypatch.setattr(review_command, "second_gaps", lambda *args: {0: 12.5})
    monkeypatch.setattr(review_command.chess.engine.SimpleEngine, "popen_uci", lambda path: Engine())
    monkeypatch.setattr(review_command.grade_command, "find_engine", lambda path: "stockfish")
    assert review_command.cached_gaps(record, grades, 0, options, tmp_path) == {0: 12.5}
    monkeypatch.setattr(review_command, "second_gaps", lambda *args: pytest.fail("Stockfish should not run again"))
    assert review_command.cached_gaps(record, grades, 0, options, tmp_path) == {0: 12.5}


class Engine:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def configure(self, settings):
        pass
