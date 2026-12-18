import chess

from chessmatch import book
from chessmatch.record import Move, Record


def entry(san, games):
    return {"san": san, "uci": "", "white": games, "draws": 0, "black": 0}


def ucis(*sans):
    board, out = chess.Board(), []
    for san in sans:
        out.append(board.push_san(san).uci())
    return out


def database(counts):
    """A pretend masters database: the number of games for each move, by position."""

    def fetch(played):
        board = chess.Board()
        for uci in played:
            board.push_uci(uci)
        return [entry(san, games) for san, games in counts.get(len(played), {}).items()]

    return fetch


def test_book_runs_until_the_first_rare_move():
    fetch = database({0: {"e4": 900}, 1: {"c5": 400}, 2: {"Nf3": 300}, 3: {"d6": 100}, 4: {"Bb5": 2}})
    assert book.book_length(ucis("e4", "c5", "Nf3", "d6", "Bb5"), fetch) == 4


def test_a_move_missing_from_the_database_ends_the_book():
    fetch = database({0: {"e4": 900}, 1: {"c5": 400}})
    assert book.book_length(ucis("e4", "e5"), fetch) == 1


def test_castling_is_matched_by_its_written_form():
    # Lichess writes castling as king-takes-rook (e1h1), python-chess as e1g1.
    line = ucis("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O")
    counts = {ply: {san: 50} for ply, san in enumerate(["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"])}
    counts[6] = {"O-O": 50}
    assert book.book_length(line, database(counts)) == 7


def test_the_book_stops_looking_after_forty_plies():
    def always(played):
        board = chess.Board()
        for uci in played:
            board.push_uci(uci)
        return [entry(board.san(move), 99) for move in board.legal_moves]

    shuffle = ["Nf3", "Nf6", "Ng1", "Ng8"] * 12  # 48 plies of knights going back and forth
    assert book.book_length(ucis(*shuffle), always) == book.MAX_PLIES


def make_record(sans):
    record = Record("game-1", "2026-12-17T15:00:00", "fable", "astra", 100.0, status="finished")
    board = chess.Board()
    for san in sans:
        side = "white" if board.turn else "black"
        move = board.push_san(san)
        record.moves.append(Move(side, san, move.uci(), board.fen(), "", "", "", 1, 0.5, 10))
    return record


def test_the_answer_is_saved_so_lichess_is_asked_once(tmp_path):
    record = make_record(["e4", "c5"])
    fetch = database({0: {"e4": 900}, 1: {"c5": 400}})
    assert book.cached_book_length(record, fetch, tmp_path) == 2

    def offline(played):
        raise AssertionError("the database should not be asked again")

    assert book.cached_book_length(record, offline, tmp_path) == 2
    assert (tmp_path / "game-1.book.json").exists()


def test_the_real_request_sends_only_the_moves(monkeypatch):
    seen = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"moves": []}'

    def urlopen(request, timeout):
        seen["url"] = request.full_url
        return Reply()

    monkeypatch.setattr(book.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(book.urllib.request, "urlopen", urlopen)
    assert book.lichess_fetch(["e2e4", "c7c5"]) == []
    assert seen["url"] == "https://explorer.lichess.ovh/masters?moves=30&play=e2e4,c7c5"

