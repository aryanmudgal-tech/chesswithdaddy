"""Label every move of a graded game and lay out its video. Run `python review.py --help` for the options."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Callable

import chess
import chess.engine

import grade as grade_command
from chessmatch import book, grade, review
from chessmatch.record import Record, load

TwoLines = Callable[[chess.Board], tuple[int, int]]  # the mover's score for the engine's top two choices


def read_options(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Label every move of a graded game and lay out its video.")
    parser.add_argument("game", help="the game to review, for example 2026-12-17-152606-fable-vs-astra")
    parser.add_argument("--depth", type=int, default=grade_command.DEFAULT_DEPTH,
                        help=f"how deep Stockfish looks for the second choice (default: {grade_command.DEFAULT_DEPTH})")
    parser.add_argument("--seconds", type=float, default=10.0,
                        help="most time Stockfish spends on one position (default: 10)")
    parser.add_argument("--engine", metavar="PATH", help="where the Stockfish program is (default: the one on your PATH)")
    return parser.parse_args(args)


def load_grades(game_id: str, folder: Path = grade.GRADES) -> dict:
    path = folder / f"{game_id}.json"
    if not path.exists():
        sys.exit(f"{game_id} hasn't been graded yet. Run `python grade.py {game_id}` first.")
    return json.loads(path.read_text(encoding="utf-8"))


def second_gaps(record: Record, grades: dict, book_plies: int, two_lines: TwoLines,
                progress=lambda done, total: None) -> dict[int, float]:
    """Where the played move was the engine's top choice, how much worse its second choice was.

    Only those positions can hold a great move, so only those are looked at again.
    """
    board, positions = chess.Board(), {}
    for ply, (move, graded) in enumerate(zip(record.moves, grades["moves"])):
        if ply >= book_plies and graded["san"] == graded["best"] and board.legal_moves.count() > 1:
            positions[ply] = board.copy(stack=False)
        board.push_uci(move.uci)
    gaps = {}
    for done, (ply, position) in enumerate(positions.items(), start=1):
        first, second = two_lines(position)
        gaps[ply] = round(grade.win_chance(first) - grade.win_chance(second), 1)
        progress(done, len(positions))
    return gaps


def stockfish_two_lines(engine: chess.engine.SimpleEngine, limit: chess.engine.Limit) -> TwoLines:
    def two_lines(board: chess.Board) -> tuple[int, int]:
        lines = engine.analyse(board, limit, multipv=2)
        scores = [line["score"].pov(board.turn).score(mate_score=grade.MATE) for line in lines]
        return scores[0], scores[-1]

    return two_lines


def cached_gaps(record: Record, grades: dict, book_plies: int, options: argparse.Namespace,
                folder: Path = book.REVIEWS) -> dict[int, float]:
    """The second-choice gaps, worked out with Stockfish only once for each depth."""
    path = folder / f"{record.id}.gaps.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["depth"] == options.depth and saved["book_plies"] == book_plies:
            return {int(ply): gap for ply, gap in saved["gaps"].items()}
    with chess.engine.SimpleEngine.popen_uci(grade_command.find_engine(options.engine)) as engine:
        engine.configure({"Threads": max(1, (os.cpu_count() or 2) - 2), "Hash": 256})
        print("Checking Stockfish's second choice wherever the top move was played...", flush=True)
        limit = chess.engine.Limit(depth=options.depth, time=options.seconds)
        gaps = second_gaps(record, grades, book_plies, stockfish_two_lines(engine, limit),
                           lambda done, total: print(f"\r  {done} of {total} positions", end="", flush=True))
        print()
    folder.mkdir(parents=True, exist_ok=True)
    saved = {"depth": options.depth, "book_plies": book_plies, "gaps": gaps}
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
    return gaps


def ghosts_for(record: Record) -> dict[int, dict]:
    """The first rejected try of every turn that had one, ready to show as a ghost."""
    board, ghosts = chess.Board(), {}
    for ply, move in enumerate(record.moves):
        if move.bad_tries:
            found = review.ghost(board, move.bad_tries[0]["move"])
            if found:
                ghosts[ply] = found
        board.push_uci(move.uci)
    return ghosts


def main(args: list[str] | None = None) -> None:
    options = read_options(args)
    game_id = Path(options.game).stem
    try:
        record = load(game_id)
    except FileNotFoundError:
        sys.exit(f"There is no saved game called {game_id}.")
    grades = load_grades(game_id)
    book_plies = book.cached_book_length(record)
    print(f"In book for {book_plies} plies ({book_plies // 2} moves).", flush=True)
    gaps = cached_gaps(record, grades, book_plies, options)
    labels = review.label_moves(grades["moves"], [move.uci for move in record.moves], book_plies, gaps)
    data = review.build_review(record, grades, labels, book_plies, ghosts_for(record))
    book.REVIEWS.mkdir(parents=True, exist_ok=True)
    path = book.REVIEWS / f"{game_id}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for side in ("white", "black"):
        counts = ", ".join(f"{label} {count}" for label, count in sorted(data["counts"][side].items()))
        print(f"  {data['names'][side]}: {counts}")
    print(f"The video will run {data['duration']:.1f} s. Saved {path.relative_to(Path(__file__).resolve().parent)}")


if __name__ == "__main__":
    main()
