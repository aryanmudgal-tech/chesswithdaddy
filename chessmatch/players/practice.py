"""A free stand-in for trying everything out without paying for a model."""

import random
import time

import chess

from chessmatch.config import Usage
from chessmatch.players.base import Answer, Turn

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


class PracticePlayer:
    def __init__(self, delay: float = 1.0, mistakes: float = 0.05, seed: int | None = None):
        self.delay = delay
        self.mistakes = mistakes  # how often it tries an illegal move on purpose
        self.random = random.Random(seed)

    def ask(self, turn: Turn, on_thinking) -> Answer:
        board = turn.board
        best = max(board.legal_moves, key=lambda m: self._score(board, m))
        san = board.san(best)
        for text in ("Looking for checks and captures. ", "Comparing the trades. ", f"Leaning towards {san}."):
            time.sleep(self.delay / 3)
            on_thinking(text)
        if self.random.random() < self.mistakes:
            return Answer("Ke9", "An illegal move, on purpose.", "", Usage(output=100))
        return Answer(san, f"Practice move: {san} looked best one move ahead.", "Keep looking one move ahead.", Usage(output=100))

    def check(self) -> None:
        pass

    def _score(self, board: chess.Board, move: chess.Move) -> float:
        """Greedy: mate, then winning captures, then a little randomness."""
        score = self.random.random()
        captured = board.piece_at(move.to_square)
        if captured:
            score += VALUES[captured.piece_type]
        if move.promotion:
            score += VALUES[move.promotion]
        moving = VALUES[board.piece_at(move.from_square).piece_type]
        board.push(move)
        if board.is_checkmate():
            score += 100
        elif board.is_attacked_by(board.turn, move.to_square):
            score -= moving
        if board.is_repetition(2):
            score -= 2
        board.pop()
        return score
