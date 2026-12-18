"""Grade every move of a saved game with a chess engine, the way Lichess does.

The engine scores every position. Each move is then judged by how much it lowered
the mover's chance of winning compared with the position before it. The formulas
and the thresholds for an inaccuracy, mistake or blunder are Lichess's, so the
numbers read like a Lichess analysis.
"""

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import chess
import chess.engine

from chessmatch.config import MODELS
from chessmatch.record import GAMES, Record

GRADES = GAMES / "grades"  # a folder of its own, so grades are never mistaken for games
MATE = 10_000  # a forced mate, in centipawns
CAP = 1_000  # anything past ten pawns counts as ten pawns, as on Lichess
LABELS = ((15, "blunder"), (10, "mistake"), (5, "inaccuracy"))  # drop in winning chances, in points
SIDES = ("white", "black")


@dataclass
class Eval:
    cp: int  # from White's side; a forced mate counts as nearly ±MATE
    text: str  # as a chess player writes it: +0.35, M3, -M2, 1-0
    best: str | None = None  # the engine's choice in this position, in UCI


@dataclass
class GradedMove:
    number: str  # "26." or "26..."
    side: str
    san: str
    best: str  # the engine's choice, in SAN
    before: str  # the evaluation before and after the move, from White's side
    after: str
    loss: int  # centipawns the move gave away, from the mover's side
    chance_before: float  # the mover's chance of winning, 0 to 100
    chance_after: float
    accuracy: float
    label: str  # "", "inaccuracy", "mistake" or "blunder"


Analyser = Callable[[chess.Board], Eval]


def win_chance(cp: int) -> float:
    """The mover's chance of winning, 0 to 100, from an evaluation on their side."""
    cp = max(-CAP, min(CAP, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def move_accuracy(before: float, after: float) -> float:
    """Lichess's score for one move, 0 to 100, from the mover's chance before and after it."""
    drop = max(0.0, before - after)
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * drop) - 3.1669))


def label(before: float, after: float) -> str:
    drop = before - after
    return next((name for size, name in LABELS if drop >= size), "")


def from_engine(info: chess.engine.InfoDict) -> Eval:
    score = info["score"].white()
    if score.is_mate():
        moves = score.mate()
        text = f"M{moves}" if moves > 0 else f"-M{-moves}"
    else:
        text = f"{score.score() / 100:+.2f}"
    line = info.get("pv")
    return Eval(score.score(mate_score=MATE), text, line[0].uci() if line else None)


def stockfish(engine: chess.engine.SimpleEngine, limit: chess.engine.Limit) -> Analyser:
    return lambda board: from_engine(engine.analyse(board, limit))


def finished(board: chess.Board) -> Eval | None:
    """Score a position where the game is over, without asking the engine."""
    if board.is_checkmate():
        return Eval(-MATE, "0-1") if board.turn == chess.WHITE else Eval(MATE, "1-0")
    if board.is_game_over(claim_draw=True):
        return Eval(0, "½-½")
    return None


def grade_moves(record: Record, analyse: Analyser, progress: Callable[[int, int], None] | None = None) -> list[GradedMove]:
    board = chess.Board()
    before = finished(board) or analyse(board)
    graded = []
    for ply, move in enumerate(record.moves):
        best = board.san(chess.Move.from_uci(before.best)) if before.best else ""
        board.push_uci(move.uci)
        after = finished(board) or analyse(board)
        sign = 1 if move.side == "white" else -1
        mine_before, mine_after = (max(-CAP, min(CAP, sign * e.cp)) for e in (before, after))
        chance_before, chance_after = win_chance(mine_before), win_chance(mine_after)
        graded.append(
            GradedMove(
                number=f"{ply // 2 + 1}{'.' if move.side == 'white' else '...'}",
                side=move.side,
                san=move.san,
                best=best,
                before=before.text,
                after=after.text,
                loss=max(0, mine_before - mine_after),
                chance_before=round(chance_before, 1),
                chance_after=round(chance_after, 1),
                accuracy=round(move_accuracy(chance_before, chance_after), 1),
                label=label(chance_before, chance_after),
            )
        )
        before = after
        if progress:
            progress(ply + 1, len(record.moves))
    return graded


def summarise(moves: list[GradedMove]) -> dict:
    count = len(moves)
    kinds = [m.label for m in moves]
    return {
        "moves": count,
        "accuracy": round(sum(m.accuracy for m in moves) / count, 1) if count else 0.0,
        "average_loss": round(sum(m.loss for m in moves) / count) if count else 0,
        "best_moves": sum(m.san == m.best for m in moves),
        "inaccuracies": kinds.count("inaccuracy"),
        "mistakes": kinds.count("mistake"),
        "blunders": kinds.count("blunder"),
    }


def save(record: Record, graded: list[GradedMove], engine: dict, folder: Path = GRADES) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "game": record.id,
        "white": record.white,
        "black": record.black,
        "result": record.score,
        "reason": record.reason,
        "engine": engine,
        "summary": {side: summarise([m for m in graded if m.side == side]) for side in SIDES},
        "moves": [asdict(m) for m in graded],
    }
    path = folder / f"{record.id}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_all(folder: Path = GRADES) -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


def moves_of(game: dict, side: str) -> list[GradedMove]:
    return [GradedMove(**m) for m in game["moves"] if m["side"] == side]


def by_model(games: list[dict]) -> dict[str, dict]:
    """Each model's moves from every game, summed up."""
    moves: dict[str, list[GradedMove]] = {}
    for game in games:
        for side in SIDES:
            moves.setdefault(game[side], []).extend(moves_of(game, side))
    return {key: summarise(found) for key, found in moves.items()}


def name(key: str) -> str:
    return MODELS[key].name if key in MODELS else key.title()


def report(games: list[dict]) -> str:
    """The grades of every game, as Markdown."""
    if not games:
        return "# Engine grades\n\nNo games have been graded yet.\n"
    engine = games[-1]["engine"]
    lines = [
        "# Engine grades",
        "",
        f"Every move was graded by {engine['name']} at depth {engine['depth']}. A move is judged by how much it "
        "lowered the mover's chance of winning, using Lichess's formulas: a drop of 5 points is an inaccuracy, "
        "10 a mistake and 15 a blunder. Evaluations are in pawns, from White's side. Average loss is in "
        "centipawns (hundredths of a pawn), with anything past ten pawns counted as ten.",
        "",
        "## Each model across all games",
        "",
        *table([(name(key), summary) for key, summary in by_model(games).items()]),
    ]
    for number, game in enumerate(games, 1):
        players = {side: name(game[side]) for side in SIDES}
        lines += [
            "",
            f"## Game {number}: {players['white']} (White) vs {players['black']} (Black)",
            "",
            f"Result: {game['result']}" + (f" by {game['reason']}" if game["reason"] else "") + ".",
            "",
            *table([(f"{players[side]} ({side.title()})", game["summary"][side]) for side in SIDES]),
            "",
        ]
        worst = [GradedMove(**m) for m in game["moves"] if m["label"] in ("mistake", "blunder")]
        if not worst:
            lines.append("Neither side made a mistake or a blunder.")
        for move in worst:
            lines.append(
                f"- **{move.number}{move.san}** by {players[move.side]}, a {move.label}: "
                f"{move.before} to {move.after}. The engine preferred {move.best}."
            )
    return "\n".join(lines) + "\n"


def table(rows: list[tuple[str, dict]]) -> list[str]:
    lines = [
        "| Player | Moves | Accuracy | Average loss | Engine's top choice | Inaccuracies | Mistakes | Blunders |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for player, s in rows:
        share = round(100 * s["best_moves"] / s["moves"]) if s["moves"] else 0
        lines.append(
            f"| {player} | {s['moves']} | {s['accuracy']}% | {s['average_loss']} | {share}% "
            f"| {s['inaccuracies']} | {s['mistakes']} | {s['blunders']} |"
        )
    return lines
