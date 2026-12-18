"""How many moves of a game are opening theory, judged by Lichess's database of master games."""

import json
import time
import urllib.request
from pathlib import Path
from typing import Callable

import chess

from chessmatch.record import GAMES, Record

REVIEWS = GAMES / "review"  # a subfolder, so these files are never mistaken for games
EXPLORER = "https://explorer.lichess.ovh/masters"
MIN_GAMES = 5  # a move counts as book once masters have played it this often here
MAX_PLIES = 40

# The moves played so far, in UCI, to the database's moves from that position.
Fetch = Callable[[list[str]], list[dict]]


def book_length(ucis: list[str], fetch: Fetch) -> int:
    """How many plies from the start were all played in master games."""
    board = chess.Board()
    for ply, uci in enumerate(ucis[:MAX_PLIES]):
        # Match by SAN: Lichess writes castling as king-takes-rook (e1h1), not e1g1.
        san = board.san(chess.Move.from_uci(uci))
        entry = next((move for move in fetch(ucis[:ply]) if move["san"] == san), None)
        if entry is None or entry["white"] + entry["draws"] + entry["black"] < MIN_GAMES:
            return ply
        board.push_uci(uci)
    return min(len(ucis), MAX_PLIES)


def lichess_fetch(played: list[str]) -> list[dict]:
    """Ask Lichess's free masters database. Only the moves are sent."""
    time.sleep(1)  # one question a second keeps well inside its limits
    url = f"{EXPLORER}?moves=30&play={','.join(played)}"
    request = urllib.request.Request(url, headers={"User-Agent": "chesswithdaddy"})
    with urllib.request.urlopen(request, timeout=15) as reply:
        return json.loads(reply.read())["moves"]


def cached_book_length(record: Record, fetch: Fetch = lichess_fetch, folder: Path = REVIEWS) -> int:
    """The book length, asking Lichess only the first time."""
    path = folder / f"{record.id}.book.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["book_plies"]
    plies = book_length([move.uci for move in record.moves], fetch)
    folder.mkdir(parents=True, exist_ok=True)
    saved = {"book_plies": plies, "source": "Lichess masters database", "min_games": MIN_GAMES}
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
    return plies
