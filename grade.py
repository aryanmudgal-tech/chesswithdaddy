"""Grade every move of saved games with Stockfish. Run `python grade.py --help` for the options."""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import chess.engine

from chessmatch import grade
from chessmatch.record import GAMES, load

DEFAULT_DEPTH = 20


def read_options(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Grade every move of saved games with the Stockfish chess engine.")
    parser.add_argument("games", nargs="*", metavar="GAME", help="games to grade (default: every finished game)")
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH,
                        help=f"how many moves ahead Stockfish looks in each position (default: {DEFAULT_DEPTH})")
    parser.add_argument("--engine", metavar="PATH", help="where the Stockfish program is (default: the one on your PATH)")
    options = parser.parse_args(args)
    if options.depth < 1:
        parser.error("--depth must be at least 1")
    return options


def finished_games(folder: Path = GAMES) -> list[str]:
    """Every finished game between real models, oldest first."""
    return [
        path.stem
        for path in sorted(folder.glob("*.json"))
        if not path.stem.startswith("practice-") and json.loads(path.read_text(encoding="utf-8"))["status"] == "finished"
    ]


def find_engine(path: str | None) -> str:
    if path:
        if not Path(path).is_file():
            sys.exit(f"There is no Stockfish at {path}.")
        return path
    found = os.environ.get("STOCKFISH") or shutil.which("stockfish")
    if not found:
        sys.exit("Stockfish isn't installed. Install it with `brew install stockfish`, or pass --engine PATH.")
    return found


def show_progress(done: int, total: int) -> None:
    print(f"\r  {done} of {total} moves graded", end="\n" if done == total else "", flush=True)


def main(args: list[str] | None = None) -> None:
    options = read_options(args)
    ids = [Path(game).stem for game in options.games] or finished_games()
    if not ids:
        sys.exit("There are no finished games to grade yet.")
    try:
        records = [load(game_id) for game_id in ids]
    except FileNotFoundError as error:
        sys.exit(f"There is no saved game called {Path(error.filename).stem}.")
    with chess.engine.SimpleEngine.popen_uci(find_engine(options.engine)) as engine:
        engine.configure({"Threads": max(1, (os.cpu_count() or 2) - 2), "Hash": 256})
        settings = {"name": engine.id.get("name", "Stockfish"), "depth": options.depth}
        analyse = grade.stockfish(engine, chess.engine.Limit(depth=options.depth))
        for record in records:
            print(f"Grading {record.id}")
            grade.save(record, grade.grade_moves(record, analyse, show_progress), settings)
    text = grade.report(grade.load_all())
    (grade.GRADES / "report.md").write_text(text, encoding="utf-8")
    print()
    print(text)
    print(f"Saved in {grade.GRADES.relative_to(Path(__file__).resolve().parent)}/")


if __name__ == "__main__":
    main()
