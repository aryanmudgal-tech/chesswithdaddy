import pytest

from chessmatch.config import Usage
from chessmatch.match import Match
from chessmatch.players.base import Answer, PlayerError
from chessmatch.record import Record, load

TEN_CENTS = Usage(output=2500)  # at $40 per million


class Scripted:
    """Plays a fixed list of moves. An exception in the list is raised instead."""

    def __init__(self, *script):
        self.script = list(script)
        self.prompts = []

    def ask(self, turn, on_thinking):
        self.prompts.append(turn.prompt)
        on_thinking("Hmm.")
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return Answer(step, f"I play {step}.", f"After {step}.", TEN_CENTS)

    def check(self):
        pass


def start(tmp_path, white, black, budget=100.0):
    record = Record("g", "2026-12-17T15:00:00", "fable", "astra", budget)
    return Match(record, {"white": white, "black": black}, tmp_path, retry_waits=(0, 0))


def play(tmp_path, white, black, **options):
    match = start(tmp_path, white, black, **options)
    match.run()
    saved = load("g", tmp_path)
    assert saved == match.record  # what's on disk is always up to date
    return saved


def test_plays_to_checkmate(tmp_path):
    record = play(tmp_path, Scripted("f3", "g4"), Scripted("e5", "Qh4"))
    assert (record.status, record.winner, record.score, record.reason) == ("finished", "black", "0-1", "checkmate")
    assert [m.san for m in record.moves] == ["f3", "e5", "g4", "Qh4#"]
    assert record.cost == {"white": pytest.approx(0.2), "black": pytest.approx(0.2)}
    assert record.moves[0].cost == pytest.approx(0.1)
    assert record.moves[0].thinking == "Hmm."


def test_resigning(tmp_path):
    record = play(tmp_path, Scripted("e4", "Resign."), Scripted("e5"))
    assert (record.winner, record.reason) == ("black", "resignation")


def test_an_illegal_move_can_be_corrected(tmp_path):
    white = Scripted("Ke3", "e4", "Resign")
    record = play(tmp_path, white, Scripted("e5"))
    assert record.moves[0].san == "e4"
    assert [t["move"] for t in record.moves[0].bad_tries] == ["Ke3"]
    assert record.moves[0].cost == pytest.approx(0.2)  # both tries are paid for
    assert '"Ke3"' in white.prompts[1] and "2 tries left" in white.prompts[1]
    assert "Ke3" not in white.prompts[2]  # a new turn starts clean


def test_three_illegal_moves_forfeit(tmp_path):
    record = play(tmp_path, Scripted("e4"), Scripted("e4", "Ke3", "nonsense"))
    assert (record.winner, record.score) == ("white", "1-0")
    assert "forfeit" in record.reason


def test_players_see_their_own_notes_but_never_the_opponents(tmp_path):
    white, black = Scripted("e4", "Nf3", "resign"), Scripted("e5", "Nc6")
    play(tmp_path, white, black)
    assert "After e4." in white.prompts[1]
    assert "After e5." not in white.prompts[1]
    assert "I play" not in "".join(white.prompts + black.prompts)


def test_a_dropped_call_is_retried_and_never_counts_as_a_bad_move(tmp_path):
    dropped = PlayerError("Lost the connection.", retry=True, usage=None)
    record = play(tmp_path, Scripted(dropped, dropped, "e4", "resign"), Scripted("e5"))
    assert record.moves[0].san == "e4"
    assert record.moves[0].bad_tries == []
    assert record.unpriced_calls == 2


def test_pauses_when_calls_keep_failing(tmp_path):
    failure = PlayerError("Busy.", retry=True, usage=TEN_CENTS)
    record = play(tmp_path, Scripted(failure, failure, failure), Scripted())
    assert record.status == "paused"
    assert record.winner is None
    assert "Busy." in record.pause_reason
    assert record.spent == pytest.approx(0.3)  # failed calls still cost money


def test_pauses_at_once_when_retrying_is_pointless(tmp_path):
    white = Scripted(PlayerError("Bad key.", retry=False), "e4")
    assert play(tmp_path, white, Scripted()).status == "paused"
    assert len(white.prompts) == 1


def test_pauses_at_the_spending_limit_and_resumes_with_a_higher_one(tmp_path):
    record = play(tmp_path, Scripted("f3", "g4"), Scripted("e5", "Qh4"), budget=0.2)
    assert (record.status, len(record.moves)) == ("paused", 2)
    assert "$0.20 spending limit" in record.pause_reason

    record.budget = 1.0
    Match(record, {"white": Scripted("g4"), "black": Scripted("Qh4")}, tmp_path).run()
    assert (record.status, record.reason) == ("finished", "checkmate")
    assert record.pause_reason == ""


def test_pausing_midway_through_a_turn_does_not_reset_the_tries(tmp_path):
    record = play(tmp_path, Scripted("Ke3", "Ke4"), Scripted(), budget=0.2)
    assert (record.status, len(record.bad_tries)) == ("paused", 2)
    record.budget = None
    Match(record, {"white": Scripted("Ke5"), "black": Scripted()}, tmp_path).run()
    assert "forfeit" in record.reason


def test_stop_pauses_after_the_move_in_progress(tmp_path):
    match = start(tmp_path, white := Scripted("e4", "d4"), Scripted("e5"))
    original = white.ask
    white.ask = lambda *a: (match.stop(), original(*a))[1]
    match.run()
    assert (match.record.status, len(match.record.moves)) == ("paused", 1)


def test_abandon_saves_at_once_and_ignores_the_late_answer(tmp_path):
    match = start(tmp_path, white := Scripted("e4"), Scripted("resign"))
    original = white.ask
    white.ask = lambda *a: (match.abandon(), original(*a))[1]
    match.run()
    saved = load("g", tmp_path)
    assert (saved.status, saved.moves, saved.unpriced_calls) == ("paused", [], 1)


def test_a_bug_pauses_instead_of_losing_the_game(tmp_path, capsys):
    record = play(tmp_path, Scripted("e4"), Scripted(KeyError("oops")))
    assert record.status == "paused"
    assert len(record.moves) == 1


def test_the_view_sends_only_new_moves(tmp_path):
    match = start(tmp_path, Scripted("f3", "g4"), Scripted("e5", "Qh4"))
    match.run()
    view = match.view(since=3)
    assert [m["san"] for m in view["moves"]] == ["Qh4#"]
    assert view["names"] == {"white": "Fable 5.2", "black": "Astra 6.3"}
