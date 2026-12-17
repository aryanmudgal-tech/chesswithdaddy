"""What a player is told. Both sides get exactly the same wording."""

import chess

from chessmatch.config import MAX_TRIES

SYSTEM = f"""You are playing one serious game of chess against another AI model. Play to win.

Rules of this match:
- Standard chess. You have no chess engine and no list of legal moves, so work out for yourself that your move is legal.
- If your move is illegal you are told why and can try again. {MAX_TRIES} bad tries in the same turn forfeit the game.
- Checkmate, stalemate, insufficient material, threefold repetition and the fifty-move rule are applied automatically.
- There is no clock. Take the time you need.

Your answer has three parts:
- move: your move in standard algebraic notation, such as Nf3, exd5, O-O or e8=Q. Write "resign" to resign.
- comment: one or two plain sentences for the people watching about what this move does. Your opponent does not see it.
- plan: short notes to yourself for your next turn. You will see these again, and nobody else playing will. You remember nothing else between turns."""

# The shape both providers are asked to answer in.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "move": {"type": "string"},
        "comment": {"type": "string"},
        "plan": {"type": "string"},
    },
    "required": ["move", "comment", "plan"],
    "additionalProperties": False,
}


def draw_board(board: chess.Board) -> str:
    rows = str(board).split("\n")
    lines = [f"{8 - i} {row}" for i, row in enumerate(rows)]
    return "\n".join(lines + ["  a b c d e f g h"])


def moves_so_far(board: chess.Board) -> str:
    if not board.move_stack:
        return "None yet. This is the first move."
    return chess.Board().variation_san(board.move_stack)


def turn_prompt(board: chess.Board, plan: str, bad_tries: list[dict]) -> str:
    color = "White" if board.turn else "Black"
    case = "uppercase" if board.turn else "lowercase"
    parts = [
        f"You are {color}. It is your turn: move {board.fullmove_number}.",
        f"Position (FEN): {board.fen()}",
        f"The board, with your pieces in {case}:\n{draw_board(board)}",
        f"Moves so far: {moves_so_far(board)}",
    ]
    if board.is_check():
        parts.append("You are in check.")
    if plan:
        parts.append(f"Your notes from your last turn:\n{plan}")
    if bad_tries:
        tried = "\n".join(f'- "{t["move"]}": {t["problem"]}' for t in bad_tries)
        left = MAX_TRIES - len(bad_tries)
        tries = "try" if left == 1 else "tries"
        parts.append(f"Already rejected this turn:\n{tried}\nYou have {left} {tries} left before you forfeit the game.")
    return "\n\n".join(parts)
