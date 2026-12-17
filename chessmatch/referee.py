"""Enforces the rules of chess. Plain code: no model has a say here."""

import re
from dataclasses import dataclass

import chess


class BadMove(Exception):
    """The move can't be played. The message is shown to the player."""


@dataclass(frozen=True)
class Result:
    winner: str | None  # "white", "black" or None for a draw
    score: str
    reason: str


def side(color: chess.Color) -> str:
    return "white" if color == chess.WHITE else "black"


def win(winner: str, reason: str) -> Result:
    return Result(winner, "1-0" if winner == "white" else "0-1", reason)


def draw(reason: str) -> Result:
    return Result(None, "1/2-1/2", reason)


def read_move(board: chess.Board, text: str) -> chess.Move:
    """Turn what a player wrote into a legal move, or raise BadMove."""
    cleaned = re.sub(r"^\d+\s*\.+\s*", "", text.strip()).rstrip("!?").strip()
    if not cleaned:
        raise BadMove("No move was given.")
    try:
        move = board.parse_san(cleaned)
    except chess.AmbiguousMoveError:
        raise BadMove(f'"{cleaned}" could mean more than one move. Say which piece moves.') from None
    except ValueError:
        try:
            move = board.parse_uci(cleaned.lower())
        except ValueError:
            raise BadMove(f'"{cleaned}" is not a legal move in this position.') from None
    if not move:  # the library allows "pass" moves; chess doesn't
        raise BadMove("You can't pass. You must make a move.")
    return move


def find_result(board: chess.Board) -> Result | None:
    """Return how the game ended, or None if it goes on."""
    if board.is_checkmate():
        return win(side(not board.turn), "checkmate")
    if board.is_stalemate():
        return draw("stalemate")
    if board.is_insufficient_material():
        return draw("insufficient material")
    if board.is_repetition(3):
        return draw("threefold repetition")
    if board.is_fifty_moves():
        return draw("fifty-move rule")
    return None
