"""What every player has in common."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import chess

from chessmatch.config import Usage


@dataclass(frozen=True)
class Turn:
    system: str
    prompt: str
    board: chess.Board  # for the practice player; real players only see the text


@dataclass(frozen=True)
class Answer:
    move: str
    comment: str
    plan: str
    usage: Usage


class PlayerError(Exception):
    """The call failed for a reason that has nothing to do with chess.

    `usage` is what the call cost, or None if the provider never said.
    """

    def __init__(self, message: str, *, retry: bool, usage: Usage | None = Usage()):
        super().__init__(message)
        self.retry = retry
        self.usage = usage


class Player(Protocol):
    def ask(self, turn: Turn, on_thinking: Callable[[str], None]) -> Answer: ...

    def check(self) -> None:
        """Confirm the key works and the model is available, without paying."""


def read_answer(text: str, usage: Usage) -> Answer:
    """Unpack a finished answer. Anything unreadable is passed on as a bad move."""
    try:
        data = json.loads(text)
        return Answer(str(data["move"]), str(data["comment"]), str(data["plan"]), usage)
    except (ValueError, KeyError, TypeError):
        return Answer(text.strip()[:80], "", "", usage)
