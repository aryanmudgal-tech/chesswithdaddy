from chessmatch.match import Match
from chessmatch.players.practice import PracticePlayer
from chessmatch.record import Record


def test_practice_games_finish_and_cost_nothing(tmp_path):
    for seed in range(3):
        record = Record(f"g{seed}", "2026-12-17T15:00:00", "practice", "practice", 1.0)
        players = {"white": PracticePlayer(0, seed=seed), "black": PracticePlayer(0, seed=seed + 100)}
        Match(record, players, tmp_path).run()
        assert record.status == "finished", record.pause_reason
        assert record.spent == 0
