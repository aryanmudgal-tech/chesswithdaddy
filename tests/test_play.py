import pytest

import play


@pytest.mark.parametrize(
    ("args", "sides"),
    [
        ([], ("fable", "astra")),
        (["--white", "astra"], ("astra", "fable")),
        (["--black", "fable"], ("astra", "fable")),
        (["--white", "fable", "--black", "fable"], ("fable", "fable")),
    ],
)
def test_choosing_sides(args, sides):
    record = play.new_record(play.read_options(args))
    assert (record.white, record.black) == sides


def test_budget_options():
    budget = lambda *args: play.new_record(play.read_options(list(args))).budget
    assert budget() == 100
    assert budget("--budget", "25") == 25
    assert budget("--no-limit") is None


@pytest.mark.parametrize(
    "args", [["--budget", "0"], ["--budget", "5", "--no-limit"], ["--resume", "--white", "astra"], ["--resume", "--effort", "max"], ["--effort", "extreme"], ["--practice", "--check"]]
)
def test_rejects_options_that_make_no_sense(args, capsys):
    with pytest.raises(SystemExit):
        play.read_options(args)


def test_effort_is_high_unless_chosen_and_reaches_both_players(monkeypatch):
    assert play.new_record(play.read_options([])).effort == "high"
    record = play.new_record(play.read_options(["--effort", "medium"]))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    assert {play.make_player(key, record.effort).effort for key in ("fable", "astra")} == {"medium"}


def test_practice_games_are_kept_out_of_git():
    assert play.new_record(play.read_options(["--practice"])).id.startswith("practice-")


def test_a_missing_key_stops_before_anything_starts(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY is missing"):
        play.make_players({"fable", "astra"})


def test_blank_lines_in_the_env_file_keep_the_shell_key(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=\nOPENAI_API_KEY=from-file\n")
    monkeypatch.setattr(play, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-shell")
    monkeypatch.setenv("OPENAI_API_KEY", "from-shell")
    play.load_keys()
    assert play.os.environ["ANTHROPIC_API_KEY"] == "from-shell"
    assert play.os.environ["OPENAI_API_KEY"] == "from-file"


def test_money_is_not_spent_without_a_yes(monkeypatch):
    record = play.new_record(play.read_options([]))
    for reply in ("", "n", "what"):
        monkeypatch.setattr("builtins.input", lambda _: reply)
        with pytest.raises(SystemExit, match="Nothing was started"):
            play.confirm(record)
    monkeypatch.setattr("builtins.input", lambda _: "y")
    play.confirm(record)
