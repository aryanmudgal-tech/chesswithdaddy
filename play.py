"""Start, resume or watch a game. Run `python play.py --help` for the options."""

import argparse
import os
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values

from chessmatch.config import DEFAULT_BUDGET, DEFAULT_EFFORT, EFFORTS, MODELS
from chessmatch.match import Match, player_names
from chessmatch.players.base import Player, PlayerError
from chessmatch.record import Record, latest, load
from chessmatch.server import serve

ENV_FILE = Path(__file__).parent / ".env"
KEY_NAMES = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


def read_options(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Watch two AI models play chess.")
    parser.add_argument("--white", choices=MODELS, help="who plays White (default: fable)")
    parser.add_argument("--black", choices=MODELS, help="who plays Black (default: the other one)")
    parser.add_argument("--effort", choices=EFFORTS, help=f"how hard both models think (default: {DEFAULT_EFFORT})")
    parser.add_argument("--budget", type=float, metavar="DOLLARS",
                        help=f"pause when the game has cost this much (default: {DEFAULT_BUDGET:.0f})")
    parser.add_argument("--no-limit", action="store_true", help="never pause because of cost")
    parser.add_argument("--yes", action="store_true", help="start without asking first")
    parser.add_argument("--no-browser", action="store_true", help="don't open the page automatically")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--practice", action="store_true", help="free game between two simple stand-ins")
    mode.add_argument("--check", action="store_true", help="test both API keys for free, then exit")
    mode.add_argument("--resume", nargs="?", const="", metavar="GAME", help="carry on a paused game (default: the latest)")
    mode.add_argument("--watch", nargs="?", const="", metavar="GAME", help="look back at a saved game (default: the latest)")
    options = parser.parse_args(args)
    if options.budget is not None and options.budget <= 0:
        parser.error("--budget must be more than 0")
    if options.budget is not None and options.no_limit:
        parser.error("choose either --budget or --no-limit")
    if options.resume is not None and (options.white or options.black or options.effort):
        parser.error("a resumed game keeps its players and effort")
    return options


def choose_sides(white: str | None, black: str | None) -> tuple[str, str]:
    """Fill in whichever side wasn't named with the other model."""
    other = {"fable": "astra", "astra": "fable"}
    if white is None:
        white = other[black] if black else "fable"
    return white, black or other[white]


def new_record(options: argparse.Namespace) -> Record:
    now = datetime.now()
    stamp = now.strftime("%Y-%m-%d-%H%M%S")
    if options.practice:
        white = black = "practice"
        game_id = f"practice-{stamp}"
    else:
        white, black = choose_sides(options.white, options.black)
        game_id = f"{stamp}-{white}-vs-{black}"
    budget = None if options.no_limit else options.budget or DEFAULT_BUDGET
    return Record(game_id, now.isoformat(timespec="seconds"), white, black, budget, options.effort or DEFAULT_EFFORT)


def find_record(game_id: str, unfinished: bool) -> Record:
    game_id = Path(game_id).stem or latest(unfinished=unfinished)
    if not game_id:
        sys.exit("There is no paused game to resume." if unfinished else "There are no saved games yet.")
    try:
        record = load(game_id)
    except FileNotFoundError:
        sys.exit(f"There is no saved game called {game_id}.")
    if unfinished and record.status == "finished":
        sys.exit(f"{game_id} is already finished. Use --watch to look back at it.")
    return record


def load_keys() -> None:
    """Keys in .env win over the shell, but blank lines in .env are ignored."""
    os.environ.update({name: value for name, value in dotenv_values(ENV_FILE).items() if value})


def make_player(key: str, effort: str) -> Player:
    if key == "practice":
        from chessmatch.players.practice import PracticePlayer

        return PracticePlayer()
    model = MODELS[key]
    if not os.environ.get(KEY_NAMES[model.provider]):
        raise PlayerError(f"{KEY_NAMES[model.provider]} is missing. Add it to the .env file.", retry=False)
    if model.provider == "anthropic":
        from chessmatch.players.anthropic_player import AnthropicPlayer

        return AnthropicPlayer(model, effort)
    from chessmatch.players.openai_player import OpenAIPlayer

    return OpenAIPlayer(model, effort)


def make_players(keys: set[str], effort: str = DEFAULT_EFFORT) -> dict[str, Player]:
    """Set up each player and prove its key works before any money is spent."""
    players, problems = {}, []
    for key in sorted(keys):
        name = MODELS[key].name if key in MODELS else "Practice player"
        try:
            players[key] = make_player(key, effort)
            players[key].check()
            print(f"  {name}: ready")
        except PlayerError as error:
            problems.append(f"  {name}: {error}")
    if problems:
        sys.exit("\n".join(problems))
    return players


def confirm(record: Record) -> None:
    names = player_names(record)
    limit = f"It pauses at ${record.budget:,.2f}." if record.budget is not None else "There is no spending limit."
    print(f"\n{names['white']} (White) vs {names['black']} (Black), both at {record.effort} effort.")
    print(f"This spends real money. {limit}")
    try:
        agreed = input("Start? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        agreed = False
    if not agreed:
        sys.exit("Nothing was started.")


def show_moves(match: Match, worker: threading.Thread) -> None:
    """Print moves as they are played, until the game ends or pauses."""
    shown = len(match.record.moves)
    notice = ""
    while True:
        running = worker.is_alive()
        view = match.view(shown)
        for move in view["moves"]:
            number = f"{shown // 2 + 1}." if move["side"] == "white" else f"{shown // 2 + 1}..."
            print(f"{number:>6} {move['san']:<8} {view['names'][move['side']]:<16} "
                  f"{move['seconds'] / 60:5.1f} min  ${move['cost']:.2f}", flush=True)
            shown += 1
        if view["notice"] != notice:
            notice = view["notice"]
            if notice:
                print(f"       {notice}", flush=True)
        if not running:
            return
        worker.join(0.5)


def play(match: Match) -> None:
    worker = threading.Thread(target=match.run, daemon=True)
    worker.start()
    try:
        show_moves(match, worker)
    except KeyboardInterrupt:
        match.stop()
        print("\nPausing after this move. Press Ctrl+C again to stop now and lose the move in progress.")
        try:
            show_moves(match, worker)
        except KeyboardInterrupt:
            match.abandon()
    record = match.record
    print()
    if record.status == "finished":
        winner = f"{match.names[record.winner]} wins" if record.winner else "Draw"
        print(f"{winner} by {record.reason}. {record.score}")
    else:
        print(f"Paused. {record.pause_reason}")
        print("Carry on with: python play.py --resume")
    print(f"Cost: ${record.spent:.2f}. Saved in games/{record.id}.pgn")


def main() -> None:
    options = read_options()
    load_keys()

    if options.check:
        make_players(set(MODELS))
        return
    if options.watch is not None:
        record = find_record(options.watch, unfinished=False)
        match = Match(record, {})
    else:
        record = new_record(options) if options.resume is None else find_record(options.resume, unfinished=True)
        if options.resume is not None and (options.budget is not None or options.no_limit):
            record.budget = options.budget
        if record.budget is not None and record.spent >= record.budget:
            sys.exit(f"This game has already cost ${record.spent:.2f} and its limit is ${record.budget:.2f}. "
                     "Raise it with --budget.")
        players = make_players({record.white, record.black}, record.effort)
        if record.white in MODELS and not options.yes:
            confirm(record)
        match = Match(record, {"white": players[record.white], "black": players[record.black]})

    address = serve(match)
    print(f"\nWatch at {address}\n")
    if not options.no_browser:
        webbrowser.open(address)
    if options.watch is None:
        play(match)
    print("The page stays open until you press Ctrl+C.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
