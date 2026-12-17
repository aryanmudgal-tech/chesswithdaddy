"""Runs a game: ask for a move, check it, save, repeat."""

import threading
import time
import traceback
from dataclasses import asdict
from pathlib import Path

import chess

from chessmatch.config import MAX_TRIES, MODELS, Usage
from chessmatch.players.base import Player, PlayerError, Turn
from chessmatch.prompts import SYSTEM, turn_prompt
from chessmatch.record import GAMES, Move, Record
from chessmatch.referee import BadMove, Result, find_result, read_move, side, win

RETRY_WAITS = (5, 30)  # seconds to wait before each retry of a failed call


class Pause(Exception):
    """Stop for now. The game can be picked up later."""


def player_names(record: Record) -> dict[str, str]:
    return {s: MODELS[k].name if k in MODELS else f"Practice {s.title()}"
            for s, k in (("white", record.white), ("black", record.black))}


class Match:
    def __init__(self, record: Record, players: dict[str, Player], folder: Path = GAMES, retry_waits=RETRY_WAITS):
        self.record = record
        self.players = players
        self.names = player_names(record)
        self.folder = folder
        self.retry_waits = retry_waits
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.closed = False
        # Only for the live viewer; never saved.
        self.thinking = ""
        self.notice = ""
        self.call_started: float | None = None

    def run(self) -> None:
        """Play until the game ends or pauses."""
        board = self.record.board()
        with self.lock:
            self.record.status, self.record.pause_reason = "playing", ""
            self._save()
        try:
            while (result := find_result(board)) is None:
                result = self._play_turn(board)
                if result:
                    break
            self._finish(result)
        except Pause as pause:
            self._pause(str(pause))
        except Exception as error:  # a bug must not cost the player a game, or you the money spent so far
            traceback.print_exc()
            self._pause(f"Something broke: {error}")

    def stop(self) -> None:
        """Pause once the move being thought about is done."""
        self.stopping.set()

    def abandon(self) -> None:
        """Pause right now, giving up on any call in progress."""
        with self.lock:
            if self.record.status != "playing":
                return
            if self.call_started is not None:
                self.record.unpriced_calls += 1
            self._pause("You stopped the game.")
            self.closed = True

    def view(self, since: int = 0) -> dict:
        """Everything the live page shows. Skips the first `since` moves."""
        with self.lock:
            state = asdict(self.record)
            state["moves"] = state["moves"][since:]
            state["since"] = since
            state["names"] = self.names
            state["spent"] = self.record.spent
            state["turn"] = "white" if len(self.record.moves) % 2 == 0 else "black"
            state["thinking"] = self.thinking
            state["notice"] = self.notice
            state["call_seconds"] = time.monotonic() - self.call_started if self.call_started else 0
            return state

    def _play_turn(self, board: chess.Board) -> Result | None:
        record = self.record
        me = side(board.turn)
        opponent = side(not board.turn)
        failures = 0
        while True:
            self._check_may_continue()
            turn = Turn(SYSTEM, turn_prompt(board, record.last_plan(me), record.bad_tries), board.copy())
            try:
                answer = self._ask(me, turn)
            except PlayerError as error:
                failures += 1
                if not error.retry or failures > len(self.retry_waits):
                    raise Pause(f"{self.names[me]} could not answer. {error}") from error
                wait = self.retry_waits[failures - 1]
                self.notice = f"{error} Trying again in {wait} seconds."
                self.stopping.wait(wait)
                continue
            self.notice = ""

            if answer.move.strip().strip(".").lower() in ("resign", "resigns"):
                return win(opponent, "resignation")
            try:
                move = read_move(board, answer.move)
            except BadMove as problem:
                with self.lock:
                    record.bad_tries.append({"move": answer.move.strip()[:80], "problem": str(problem)})
                    self._save()
                if len(record.bad_tries) >= MAX_TRIES:
                    return win(opponent, f"forfeit after {MAX_TRIES} illegal moves in one turn")
                continue

            with self.lock:
                san = board.san(move)
                board.push(move)
                record.moves.append(
                    Move(me, san, move.uci(), board.fen(), answer.comment, answer.plan, self.thinking.strip(),
                         record.turn_seconds, record.turn_cost, record.turn_tokens, record.bad_tries)
                )
                record.bad_tries = []
                record.turn_seconds, record.turn_cost, record.turn_tokens = 0.0, 0.0, 0
                self.thinking = ""
                self._save()
            return None

    def _ask(self, me: str, turn: Turn):
        with self.lock:
            self.thinking = ""
            self.call_started = time.monotonic()
        usage: Usage | None = None
        try:
            answer = self.players[me].ask(turn, self._hear)
            usage = answer.usage
            return answer
        except PlayerError as error:
            usage = error.usage
            raise
        finally:
            self._charge(me, usage)

    def _hear(self, text: str) -> None:
        with self.lock:
            self.thinking += text

    def _charge(self, me: str, usage: Usage | None) -> None:
        record = self.record
        with self.lock:
            seconds = time.monotonic() - self.call_started
            self.call_started = None
            record.seconds[me] += seconds
            record.turn_seconds += seconds
            if usage is None:
                record.unpriced_calls += 1
            else:
                model = MODELS.get(getattr(record, me))
                cost = model.cost(usage) if model else 0.0
                record.cost[me] += cost
                record.turn_cost += cost
                record.tokens[me] += usage.output
                record.turn_tokens += usage.output
            self._save()

    def _check_may_continue(self) -> None:
        if self.stopping.is_set():
            raise Pause("You paused the game.")
        budget = self.record.budget
        if budget is not None and self.record.spent >= budget:
            raise Pause(f"Reached the ${budget:,.2f} spending limit.")

    def _pause(self, reason: str) -> None:
        with self.lock:
            self.record.status, self.record.pause_reason = "paused", reason
            self._save()

    def _finish(self, result: Result) -> None:
        with self.lock:
            record = self.record
            record.status = "finished"
            record.winner, record.score, record.reason = result.winner, result.score, result.reason
            self._save()

    def _save(self) -> None:
        if not self.closed:
            self.record.save(self.names, self.folder)
