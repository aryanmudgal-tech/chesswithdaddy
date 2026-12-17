"""One game's full history, saved to disk after every step."""

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

import chess
import chess.pgn

from chessmatch.config import DEFAULT_EFFORT

GAMES = Path(__file__).resolve().parent.parent / "games"


@dataclass
class Move:
    side: str
    san: str
    uci: str
    fen: str  # the position after the move
    comment: str
    plan: str
    thinking: str  # the provider's summary of the model's thinking
    seconds: float
    cost: float
    output_tokens: int
    bad_tries: list[dict] = field(default_factory=list)


@dataclass
class Record:
    id: str
    started: str
    white: str  # keys from config.MODELS, or "practice"
    black: str
    budget: float | None  # None means no limit
    effort: str = DEFAULT_EFFORT  # the same for both sides, for the whole game
    status: str = "playing"  # playing, paused or finished
    pause_reason: str = ""
    winner: str | None = None
    score: str = "*"
    reason: str = ""
    moves: list[Move] = field(default_factory=list)
    # Kept outside `moves` so a paused turn can't reset its tries or its cost.
    bad_tries: list[dict] = field(default_factory=list)
    turn_seconds: float = 0.0
    turn_cost: float = 0.0
    turn_tokens: int = 0
    cost: dict[str, float] = field(default_factory=lambda: {"white": 0.0, "black": 0.0})
    seconds: dict[str, float] = field(default_factory=lambda: {"white": 0.0, "black": 0.0})
    tokens: dict[str, int] = field(default_factory=lambda: {"white": 0, "black": 0})
    # Calls that broke off before the provider said what they cost.
    unpriced_calls: int = 0

    @property
    def spent(self) -> float:
        return sum(self.cost.values())

    def board(self) -> chess.Board:
        """Replay the moves, so the board knows about repetitions."""
        board = chess.Board()
        for move in self.moves:
            board.push_uci(move.uci)
        return board

    def last_plan(self, side: str) -> str:
        return next((m.plan for m in reversed(self.moves) if m.side == side), "")

    def pgn(self, names: dict[str, str]) -> str:
        game = chess.pgn.Game()
        game.headers["Event"] = "Chess With Daddy"
        game.headers["Site"] = "?"
        game.headers["Date"] = self.started[:10].replace("-", ".")
        game.headers["Round"] = "1"
        game.headers["White"] = names["white"]
        game.headers["Black"] = names["black"]
        game.headers["Result"] = self.score
        game.headers["Effort"] = self.effort
        if self.reason:
            game.headers["Termination"] = self.reason
        node = game
        for move in self.moves:
            node = node.add_variation(chess.Move.from_uci(move.uci))
            node.comment = move.comment.replace("{", "(").replace("}", ")")
        return str(game) + "\n"

    def save(self, names: dict[str, str], folder: Path = GAMES) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        _write(folder / f"{self.id}.json", json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n")
        _write(folder / f"{self.id}.pgn", self.pgn(names))


def load(game_id: str, folder: Path = GAMES) -> Record:
    data = json.loads((folder / f"{game_id}.json").read_text(encoding="utf-8"))
    data["moves"] = [Move(**move) for move in data["moves"]]
    return Record(**data)


def latest(folder: Path = GAMES, unfinished: bool = False) -> str | None:
    """The id of the most recently saved game."""
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        if not unfinished or json.loads(path.read_text(encoding="utf-8"))["status"] != "finished":
            return path.stem
    return None


def _write(path: Path, text: str) -> None:
    """Write in one step, so a crash can't leave half a file."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
