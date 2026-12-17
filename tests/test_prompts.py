import chess

from chessmatch.prompts import turn_prompt


def board_after(*sans):
    board = chess.Board()
    for san in sans:
        board.push_san(san)
    return board


def test_first_move():
    text = turn_prompt(chess.Board(), "", [])
    assert "You are White" in text
    assert "This is the first move" in text
    assert "notes" not in text
    assert "rejected" not in text


def test_shows_position_history_and_own_notes():
    board = board_after("e4", "e5", "Nf3")
    text = turn_prompt(board, "Defend e5.", [])
    assert "You are Black" in text
    assert board.fen() in text
    assert "1. e4 e5 2. Nf3" in text
    assert "Defend e5." in text
    assert "2 P P P P . P P P" in text


def test_says_when_in_check():
    assert "You are in check." in turn_prompt(board_after("e4", "f5", "Qh5+"), "", [])


def test_never_lists_the_legal_moves():
    text = turn_prompt(chess.Board(), "", [])
    assert "Nc3" not in text and "g1f3" not in text


def test_lists_rejected_moves_and_tries_left():
    text = turn_prompt(chess.Board(), "", [{"move": "Ke3", "problem": "Not legal."}, {"move": "Qh5", "problem": "Blocked."}])
    assert '"Ke3": Not legal.' in text
    assert "You have 1 try left" in text
