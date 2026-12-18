import json
import shutil

import chess
import chess.engine
import pytest

import grade as grade_command
from chessmatch import grade
from chessmatch.grade import CAP, MATE, Eval
from chessmatch.record import Move, Record, latest

NAMES = {"white": "Fable 5.2", "black": "Astra 6.3"}

# Scholar's mate, with what a pretend engine thinks of each position (White's side).
SCHOLARS_MATE = ["e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#"]
PRETEND_ENGINE = [
    Eval(30, "+0.30", "e2e4"),
    Eval(30, "+0.30", "e7e5"),
    Eval(30, "+0.30", "g1f3"),
    Eval(0, "+0.00", "b8c6"),  # Qh5 gave away a little
    Eval(0, "+0.00", "f1c4"),
    Eval(0, "+0.00", "g7g6"),  # g6 holds; Nf6 allows mate
    Eval(MATE - 1, "M1", "h5f7"),
]


def make_record(sans, game_id="game-1", status="finished", white="fable", black="astra"):
    record = Record(game_id, "2026-12-17T15:00:00", white, black, 100.0, status=status)
    board = chess.Board()
    for san in sans:
        side = "white" if board.turn else "black"
        move = board.push_san(san)
        record.moves.append(Move(side, san, move.uci(), board.fen(), "", "", "", 1, 0.5, 10))
    return record


def pretend_engine(board):
    assert not board.is_game_over(), "finished positions are scored without the engine"
    return PRETEND_ENGINE[board.ply()]


def graded_scholars_mate():
    return grade.grade_moves(make_record(SCHOLARS_MATE), pretend_engine)


# The maths, which follows Lichess


def test_a_level_position_is_an_even_chance():
    assert grade.win_chance(0) == 50


def test_chances_for_both_sides_add_up_to_100():
    assert grade.win_chance(300) + grade.win_chance(-300) == pytest.approx(100)


def test_chances_stop_growing_past_ten_pawns():
    assert grade.win_chance(MATE) == grade.win_chance(CAP)
    assert grade.win_chance(200) < grade.win_chance(400) < grade.win_chance(CAP)


def test_a_move_that_keeps_the_chances_is_fully_accurate():
    assert grade.move_accuracy(60, 60) == pytest.approx(100, abs=0.01)
    assert grade.move_accuracy(60, 80) == pytest.approx(100, abs=0.01)


def test_throwing_away_a_won_game_scores_near_zero():
    assert 0 <= grade.move_accuracy(99, 1) < 5


@pytest.mark.parametrize(
    "drop, expected",
    [(-10, ""), (4.9, ""), (5, "inaccuracy"), (9.9, "inaccuracy"), (10, "mistake"), (15, "blunder"), (60, "blunder")],
)
def test_moves_are_labelled_by_how_much_they_lower_the_chances(drop, expected):
    assert grade.label(70, 70 - drop) == expected


def test_engine_scores_are_turned_to_whites_side():
    info = {"score": chess.engine.PovScore(chess.engine.Cp(35), chess.BLACK), "pv": [chess.Move.from_uci("e7e5")]}
    assert grade.from_engine(info) == Eval(-35, "-0.35", "e7e5")


def test_forced_mates_are_written_the_chess_way():
    assert grade.from_engine({"score": chess.engine.PovScore(chess.engine.Mate(3), chess.WHITE)}) == Eval(MATE - 3, "M3")
    assert grade.from_engine({"score": chess.engine.PovScore(chess.engine.Mate(-2), chess.WHITE)}) == Eval(2 - MATE, "-M2")


# Grading a whole game


def test_every_move_gets_a_grade():
    graded = graded_scholars_mate()
    assert [m.number + m.san for m in graded] == ["1.e4", "1...e5", "2.Qh5", "2...Nc6", "3.Bc4", "3...Nf6", "4.Qxf7#"]


def test_the_move_that_allows_mate_is_a_blunder():
    blunder = graded_scholars_mate()[5]
    assert (blunder.san, blunder.best, blunder.label) == ("Nf6", "g6", "blunder")
    assert blunder.before == "+0.00" and blunder.after == "M1"
    assert blunder.loss == CAP
    assert blunder.accuracy == pytest.approx(9.9, abs=0.1)  # from a 50% chance down to 2.5%


def test_a_small_slip_is_not_labelled():
    slip = graded_scholars_mate()[2]
    assert (slip.san, slip.best, slip.loss, slip.label) == ("Qh5", "Nf3", 30, "")


def test_black_is_graded_from_blacks_side():
    reply = graded_scholars_mate()[1]
    assert (reply.loss, reply.label) == (0, "")
    assert reply.chance_before == reply.chance_after < 50


def test_checkmate_is_scored_without_the_engine():
    mate = graded_scholars_mate()[-1]
    assert (mate.san, mate.best, mate.after, mate.loss, mate.label) == ("Qxf7#", "Qxf7#", "1-0", 0, "")


def test_progress_is_reported_after_each_move():
    seen = []
    grade.grade_moves(make_record(SCHOLARS_MATE), pretend_engine, progress=lambda done, total: seen.append((done, total)))
    assert seen == [(n, 7) for n in range(1, 8)]


def test_a_summary_counts_each_kind_of_error():
    black = [m for m in graded_scholars_mate() if m.side == "black"]
    summary = grade.summarise(black)
    assert summary["moves"] == 3
    assert summary["best_moves"] == 2  # e5 and Nc6 were the engine's choices; Nf6 wasn't
    assert (summary["inaccuracies"], summary["mistakes"], summary["blunders"]) == (0, 0, 1)
    assert summary["average_loss"] == round(CAP / 3)
    assert 0 < summary["accuracy"] < 100


# Saving and the report


def test_grades_are_saved_where_they_cant_be_mistaken_for_games(tmp_path):
    record = make_record(SCHOLARS_MATE)
    record.save(NAMES, tmp_path)
    path = grade.save(record, graded_scholars_mate(), {"name": "Stockfish", "depth": 8}, tmp_path / "grades")
    assert path == tmp_path / "grades" / "game-1.json"
    assert latest(tmp_path) == "game-1"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["summary"]["black"]["blunders"] == 1
    assert len(data["moves"]) == 7


def test_the_report_names_the_models_and_their_worst_moves(tmp_path):
    record = make_record(SCHOLARS_MATE)
    grade.save(record, graded_scholars_mate(), {"name": "Stockfish 19", "depth": 8}, tmp_path)
    text = grade.report(grade.load_all(tmp_path))
    assert "Fable 5.2" in text and "Astra 6.3" in text
    assert "3...Nf6" in text and "blunder" in text
    assert "Stockfish 19" in text and "depth 8" in text


def test_the_report_adds_up_each_model_across_games(tmp_path):
    first = make_record(SCHOLARS_MATE, "game-1", white="fable", black="astra")
    second = make_record(SCHOLARS_MATE, "game-2", white="astra", black="fable")
    for record in (first, second):
        grade.save(record, grade.grade_moves(record, pretend_engine), {"name": "Stockfish", "depth": 8}, tmp_path)
    totals = grade.by_model(grade.load_all(tmp_path))
    assert totals["fable"]["moves"] == totals["astra"]["moves"] == 7
    assert totals["fable"]["blunders"] == totals["astra"]["blunders"] == 1


# The grade command


def test_the_command_grades_only_finished_real_games(tmp_path):
    make_record(["e4"], "2026-12-17-100000-fable-vs-astra").save(NAMES, tmp_path)
    make_record(["e4"], "2026-12-17-110000-astra-vs-fable", status="playing").save(NAMES, tmp_path)
    make_record(["e4"], "practice-2026-12-17-120000", white="practice", black="practice").save(NAMES, tmp_path)
    assert grade_command.finished_games(tmp_path) == ["2026-12-17-100000-fable-vs-astra"]


def test_the_command_explains_how_to_get_stockfish(monkeypatch):
    monkeypatch.delenv("STOCKFISH", raising=False)
    monkeypatch.setattr(grade_command.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit, match="Stockfish isn't installed"):
        grade_command.find_engine(None)


def test_the_command_rejects_a_missing_engine_path(tmp_path):
    with pytest.raises(SystemExit, match="There is no Stockfish at"):
        grade_command.find_engine(str(tmp_path / "nope"))


def test_the_command_rejects_a_depth_below_one():
    with pytest.raises(SystemExit):
        grade_command.read_options(["--depth", "0"])


@pytest.mark.skipif(not shutil.which("stockfish"), reason="Stockfish isn't installed")
def test_real_stockfish_scores_the_start_as_roughly_level():
    with chess.engine.SimpleEngine.popen_uci(shutil.which("stockfish")) as engine:
        start = grade.stockfish(engine, chess.engine.Limit(depth=8))(chess.Board())
    assert -100 < start.cp < 100
    assert chess.Move.from_uci(start.best) in chess.Board().legal_moves
