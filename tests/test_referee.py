import chess
import pytest

from chessmatch.referee import BadMove, find_result, read_move


@pytest.mark.parametrize("text", ["e4", "e2e4", " e4 ", "1. e4", "1.e4", "e4!", "e4!?"])
def test_accepts_the_usual_ways_to_write_a_move(text):
    assert read_move(chess.Board(), text) == chess.Move.from_uci("e2e4")


def test_accepts_black_move_numbers():
    board = chess.Board()
    board.push_san("e4")
    assert read_move(board, "1... e5") == chess.Move.from_uci("e7e5")


@pytest.mark.parametrize("text", ["O-O", "0-0", "e1g1"])
def test_accepts_castling(text):
    board = chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    assert read_move(board, text) == chess.Move.from_uci("e1g1")


@pytest.mark.parametrize("text", ["a8=Q", "a7a8q", "a8=Q+"])
def test_accepts_promotion(text):
    board = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    assert read_move(board, text) == chess.Move.from_uci("a7a8q")


# "--", "Z0" and "0000" are "pass" moves that the chess library would allow.
@pytest.mark.parametrize("text", ["e5", "Ke2", "banana", "", "--", "Z0", "0000", "e2e5"])
def test_rejects_moves_that_are_not_legal(text):
    with pytest.raises(BadMove):
        read_move(chess.Board(), text)


def test_explains_an_ambiguous_move():
    board = chess.Board("4k3/8/8/8/8/8/4K3/R6R w - - 0 1")
    with pytest.raises(BadMove, match="more than one"):
        read_move(board, "Rd1")


def test_game_in_progress_has_no_result():
    assert find_result(chess.Board()) is None


def test_checkmate():
    board = chess.Board()
    for san in ["f3", "e5", "g4", "Qh4#"]:
        board.push_san(san)
    result = find_result(board)
    assert (result.winner, result.score, result.reason) == ("black", "0-1", "checkmate")


def test_stalemate():
    result = find_result(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))
    assert (result.winner, result.score, result.reason) == (None, "1/2-1/2", "stalemate")


def test_insufficient_material():
    assert find_result(chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")).reason == "insufficient material"


def test_threefold_repetition_is_called_only_on_the_third_time():
    board = chess.Board()
    shuffle = ["Nf3", "Nf6", "Ng1", "Ng8"]
    for san in shuffle + shuffle[:3]:
        board.push_san(san)
        assert find_result(board) is None
    board.push_san(shuffle[3])
    assert find_result(board).reason == "threefold repetition"


def test_fifty_move_rule():
    assert find_result(chess.Board("4k3/8/8/8/8/8/8/R3K3 b - - 99 80")) is None
    assert find_result(chess.Board("4k3/8/8/8/8/8/8/R3K3 b - - 100 80")).reason == "fifty-move rule"
