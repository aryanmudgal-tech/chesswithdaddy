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
