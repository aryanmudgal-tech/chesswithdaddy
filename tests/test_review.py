import chess
import pytest

from chessmatch import review


def ucis(*sans, start=chess.STARTING_FEN):
    board, out = chess.Board(start), []
    for san in sans:
        out.append(board.push_san(san).uci())
    return out


def graded(san, best, before, after):
    return {"san": san, "best": best, "chance_before": before, "chance_after": after}


# Bands by how much winning chance a move gave away


@pytest.mark.parametrize(
    "drop, expected",
    [(0, "excellent"), (2, "excellent"), (2.1, "good"), (5, "good"), (5.1, "inaccuracy"), (10, "inaccuracy"),
     (10.1, "mistake"), (20, "mistake"), (20.1, "blunder"), (70, "blunder")],
)
def test_bands_follow_the_lost_winning_chance(drop, expected):
    assert review.band(drop, is_best=False) == expected


def test_the_engines_own_choice_is_best_whatever_the_numbers_say():
    assert review.band(0.4, is_best=True) == "best"


# Sacrifices


def sacrifice(fen, san):
    board = chess.Board(fen)
    return review.sacrifices(board, board.parse_san(san))


def test_a_queen_put_where_a_pawn_can_take_it_is_a_sacrifice():
    assert sacrifice("4k3/8/4p3/8/8/8/8/3QK3 w - - 0 1", "Qd5")


def test_a_piece_left_undefended_where_it_can_be_taken_is_a_sacrifice():
    assert sacrifice("2r1k3/8/8/8/8/8/8/1N2K3 w - - 0 1", "Nc3")


def test_a_defended_piece_attacked_only_by_dearer_pieces_is_safe():
    assert not sacrifice("2r1k3/8/8/8/8/8/1P6/1N2K3 w - - 0 1", "Nc3")


def test_an_even_trade_is_not_a_sacrifice():
    assert not sacrifice("4k3/8/8/8/8/8/r7/R3K3 w - - 0 1", "Rxa2")


def test_a_piece_whose_capture_loses_more_back_is_not_a_sacrifice():
    # Game 1, move 26: Qxc4 can be taken by the knight, but then Rxa1 wins Black's queen.
    assert not sacrifice("5rk1/4bppp/3n4/4pPP1/1pr1P3/1P1Q4/1PK1N2P/q2R3R w - - 0 26", "Qxc4")


def test_a_piece_that_cannot_legally_be_taken_is_not_a_sacrifice():
    # The bishop on b5 pins the knight on d7 to its king, so the queen on c5 is safe.
    assert not sacrifice("4k3/3n4/8/1B6/8/8/8/2Q3K1 w - - 0 1", "Qc5")


def test_pawn_moves_are_never_sacrifices():
    assert not sacrifice("4k3/8/4p3/8/8/8/3P4/4K3 w - - 0 1", "d4")


# Labels, in order of precedence


def test_book_moves_are_book_even_when_the_engine_dislikes_them():
    labels = review.label_moves([graded("e4", "d4", 52, 20), graded("e5", "e5", 80, 80)], ucis("e4", "e5"), 2, {})
    assert labels == ["book", "book"]


def test_a_best_move_that_gives_up_material_is_brilliant():
    start = "4k3/8/4p3/8/8/8/8/3QK3 w - - 0 1"
    moves = [graded("Qd5", "Qd5", 60, 60)]
    assert review.label_moves(moves, ucis("Qd5", start=start), 0, {}, start) == ["brilliant"]


def test_no_brilliant_when_already_winning_comfortably():
    start = "4k3/8/4p3/8/8/8/8/3QK3 w - - 0 1"
    moves = [graded("Qd5", "Qd5", 85, 85)]
    assert review.label_moves(moves, ucis("Qd5", start=start), 0, {}, start) == ["best"]


def test_the_only_good_move_is_great():
    moves = [graded("e4", "e4", 50, 50), graded("e5", "e5", 50, 50)]
    assert review.label_moves(moves, ucis("e4", "e5"), 0, {0: 12.0, 1: 9.9}) == ["great", "best"]


def test_a_forced_move_is_not_great():
    start = "4k2r/8/8/8/8/5q2/8/7K w - - 0 1"  # in check, with Kg1 the only way out
    assert chess.Board(start).legal_moves.count() == 1
    moves = [graded("Kg1", "Kg1", 0, 0)]
    assert review.label_moves(moves, ucis("Kg1", start=start), 0, {0: 50.0}, start) == ["best"]


def test_taking_back_on_the_square_just_captured_on_is_not_great():
    # 1.e4 d5 2.exd5 Qxd5: the queen takes back on d5.
    moves = [graded(san, san, 50, 50) for san in ("e4", "d5", "exd5", "Qxd5")]
    labels = review.label_moves(moves, ucis("e4", "d5", "exd5", "Qxd5"), 0, {2: 15.0, 3: 15.0})
    assert labels == ["best", "best", "great", "best"]


def test_taking_a_more_valuable_piece_is_not_great():
    start = "4k3/8/8/3q4/8/4N3/8/4K3 w - - 0 1"  # the knight takes a free queen
    moves = [graded("Nxd5", "Nxd5", 50, 90)]
    assert review.label_moves(moves, ucis("Nxd5", start=start), 0, {0: 40.0}, start) == ["best"]


def test_letting_a_winning_chance_slip_after_a_blunder_is_a_miss():
    moves = [graded("e4", "d4", 50, 17), graded("Nf6", "e5", 83, 55)]
    assert review.label_moves(moves, ucis("e4", "Nf6"), 0, {}) == ["blunder", "miss"]


def test_no_miss_when_the_blunder_left_the_game_level():
    moves = [graded("e4", "d4", 80, 50), graded("Nf6", "e5", 50, 25)]
    assert review.label_moves(moves, ucis("e4", "Nf6"), 0, {}) == ["blunder", "blunder"]


# Where an illegal move tried to go, for the bloopers

GAME_1_MOVE_23 = "2r2rk1/3nbppp/3n4/4pPP1/1pB1P3/1P1QB3/1PK4P/q1NR3R b - - 2 23"
GAME_1_MOVE_52 = "2K5/6pk/3Q1p2/3RpP2/3bP3/7p/8/8 w - - 0 52"


def test_a_pawn_pushed_onto_a_taken_square():
    assert review.ghost(chess.Board(GAME_1_MOVE_23), "e4") == {
        "san": "e4", "from": "e5", "to": "e4", "piece": "p", "reason": "e4 is taken"}


def test_a_rook_sliding_through_a_piece():
    assert review.ghost(chess.Board(GAME_1_MOVE_52), "Rd3") == {
        "san": "Rd3", "from": "d5", "to": "d3", "piece": "R", "reason": "the bishop on d4 is in the way"}


def test_a_move_onto_your_own_piece():
    ghost = review.ghost(chess.Board(), "Nd2")
    assert (ghost["from"], ghost["reason"]) == ("b1", "your own pawn is on d2")


def test_a_move_that_leaves_the_king_in_check():
    board = chess.Board("4k3/8/8/8/8/8/4R3/4K2r w - - 0 1")
    assert review.ghost(board, "Re3")["reason"] == "the king would be in check"


@pytest.mark.parametrize("san", ["Ke9", "O-O", "Nf3", "hello"])
def test_moves_with_no_piece_to_make_them_have_no_ghost(san):
    assert review.ghost(chess.Board(GAME_1_MOVE_52), san) is None


# The video's timeline and data

from chessmatch.record import Move, Record  # noqa: E402


def scene(label="best", cost=0.05, san="Nf3", ghost=None):
    return {"label": label, "cost": cost, "san": san, "ghost": ghost}


def game_one_shape():
    """Roughly game 1: 34 book plies, 22 tense ones, then a long ending with two queenings and a mate."""
    moves = [scene("book") for _ in range(34)]
    tense = ["blunder", "best", "best", "mistake", "best", "best", "best", "blunder", "best", "best", "best",
             "blunder", "miss", "best", "blunder", "miss", "blunder", "best", "best", "best", "best", "best"]
    moves += [scene(label) for label in tense]
    moves[45]["ghost"] = {"from": "e5", "to": "e4"}
    moves += [scene() for _ in range(55)]
    moves[83]["san"], moves[99]["san"], moves[-1]["san"] = "b8=Q+", "c8=Q", "Qh7#"
    moves[102]["ghost"] = {"from": "d5", "to": "d3"}
    return moves


def test_the_timeline_runs_without_gaps_from_zero():
    timeline = review.build_timeline(game_one_shape(), 34)
    assert timeline[0] == {"kind": "hook", "start": 0.0, "end": review.HOOK}
    for earlier, later in zip(timeline, timeline[1:]):
        assert later["start"] == pytest.approx(earlier["end"])
    assert timeline[-1]["kind"] == "review"


def test_game_one_makes_a_video_of_about_seventy_seconds():
    assert 60 <= review.build_timeline(game_one_shape(), 34)[-1]["end"] <= 80


def test_book_moves_are_quick_and_turning_points_are_held():
    moves = {e["ply"]: e for e in review.build_timeline(game_one_shape(), 34) if e["kind"] == "move"}
    assert moves[0]["pace"] == "book" and moves[0]["end"] - moves[0]["start"] == pytest.approx(review.BOOK)
    assert moves[34]["pace"] == "slow" and moves[34]["key"]  # the first blunder out of book
    assert moves[35]["pace"] == "slow" and not moves[35]["key"]
    assert moves[48]["key"] and moves[48]["end"] - moves[48]["start"] == pytest.approx(review.SLOW_KEY)


def test_the_slow_part_ends_three_moves_after_the_last_error():
    moves = {e["ply"]: e for e in review.build_timeline(game_one_shape(), 34) if e["kind"] == "move"}
    assert moves[50 + 6]["pace"] == "slow"
    assert moves[50 + 7]["pace"] == "fast"


def test_the_ending_slows_down_for_queening_and_mate():
    moves = {e["ply"]: e for e in review.build_timeline(game_one_shape(), 34) if e["kind"] == "move"}
    assert moves[83]["key"] and moves[99]["key"] and moves[110]["key"]
    assert not moves[84]["key"]
    assert moves[110]["end"] - moves[110]["start"] == pytest.approx(review.FAST_KEY + review.LAST_HOLD)


def test_a_blooper_plays_just_before_its_move():
    timeline = review.build_timeline(game_one_shape(), 34)
    bloopers = [i for i, e in enumerate(timeline) if e["kind"] == "blooper"]
    assert [timeline[i]["ply"] for i in bloopers] == [45, 102]
    for i in bloopers:
        assert timeline[i + 1] == {**timeline[i + 1], "kind": "move", "ply": timeline[i]["ply"]}


def small_game(*sans, white="fable", black="astra"):
    record = Record("game-1", "2026-12-17T15:00:00", white, black, 100.0, status="finished",
                    winner="white", score="1-0", reason="checkmate")
    board = chess.Board()
    for san in sans:
        side = "white" if board.turn else "black"
        move = board.push_san(san)
        record.moves.append(Move(side, san, move.uci(), board.fen(), "", "", "", 30, 0.25, 1000))
    record.cost = {"white": 0.25 * ((len(sans) + 1) // 2), "black": 0.25 * (len(sans) // 2)}
    record.seconds = {"white": 30.0 * ((len(sans) + 1) // 2), "black": 30.0 * (len(sans) // 2)}
    record.tokens = {"white": 1000 * ((len(sans) + 1) // 2), "black": 1000 * (len(sans) // 2)}
    grades = {
        "summary": {"white": {"accuracy": 91.5}, "black": {"accuracy": 88.0}},
        "moves": [{"after": "+0.30", "chance_before": 50.0, "chance_after": 50.0} for _ in sans],
    }
    return record, grades


ITALIAN = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"]


def test_the_review_has_everything_the_video_draws():
    record, grades = small_game(*ITALIAN)
    labels = ["book"] * 4 + ["best", "blunder", "best"]
    data = review.build_review(record, grades, labels, 4, {})
    assert data["names"] == {"white": "Fable 5.2", "black": "Astra 6.3"}
    assert data["full_names"] == {"white": "Claude Fable 5.2", "black": "GPT-6.3 Astra"}
    assert data["result"] == {"score": "1-0", "winner": "white", "reason": "checkmate"}
    first = data["moves"][0]
    assert (first["number"], first["san"], first["side"], first["label"]) == ("1.", "e4", "white", "book")
    assert first["fen_before"] == chess.STARTING_FEN
    assert data["moves"][1]["number"] == "1..."
    assert data["duration"] == data["timeline"][-1]["end"]


def test_castling_slides_the_rook_too():
    record, grades = small_game(*ITALIAN)
    data = review.build_review(record, grades, ["best"] * 7, 0, {})
    assert data["moves"][6]["slides"] == [["e1", "g1"], ["h1", "f1"]]
    assert data["moves"][0]["slides"] == [["e2", "e4"]]


def test_the_eval_bar_shows_whites_chance_for_both_sides():
    record, grades = small_game("e4", "e5")
    grades["moves"] = [{"after": "+1.00", "chance_before": 50.0, "chance_after": 68.0},
                       {"after": "+0.50", "chance_before": 32.0, "chance_after": 41.0}]
    data = review.build_review(record, grades, ["best", "best"], 0, {})
    assert [m["white_chance"] for m in data["moves"]] == [68.0, 59.0]
    assert data["start_white_chance"] == 50.0


def test_label_counts_and_money_on_errors_add_up():
    record, grades = small_game(*ITALIAN)
    labels = ["book", "book", "blunder", "miss", "best", "blunder", "best"]
    data = review.build_review(record, grades, labels, 2, {})
    assert sum(data["counts"]["white"].values()) == 4 and sum(data["counts"]["black"].values()) == 3
    assert data["counts"]["black"]["blunder"] == 1 and data["counts"]["black"]["miss"] == 1
    assert data["wasted"] == {"white": 0.25, "black": 0.5}
    assert data["accuracy"] == {"white": 91.5, "black": 88.0}


def test_captions_name_the_book_length_and_a_clean_finish():
    record, grades = small_game(*ITALIAN)
    labels = ["book"] * 4 + ["blunder", "best", "best"]
    captions = review.build_review(record, grades, labels, 4, {})["captions"]
    assert captions[0]["text"] == "2 moves of grandmaster theory"
    assert any(c["text"] == "Out of the book" for c in captions)


def test_an_expensive_error_gets_a_caption_with_its_price():
    record, grades = small_game(*ITALIAN)
    record.moves[4].cost, record.moves[4].seconds = 2.43, 659
    labels = ["book"] * 4 + ["blunder", "best", "best"]
    captions = review.build_review(record, grades, labels, 4, {})["captions"]
    assert any(c["text"] == "Fable 5.2 thinks for 11 minutes, spends $2.43, and blunders" for c in captions)


def test_a_cheap_error_gets_no_price_caption():
    record, grades = small_game(*ITALIAN)
    labels = ["book"] * 4 + ["blunder", "best", "best"]
    captions = review.build_review(record, grades, labels, 4, {})["captions"]
    assert not any("spends" in c["text"] for c in captions)
