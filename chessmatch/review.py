"""Turn a graded game into a move-by-move review, and into the scenes of a video.

Every move gets one label. In order of precedence:

  book        still in master games (see book.py)
  brilliant   best or excellent, gives up material, and the mover wasn't already winning comfortably
  great       Stockfish's top move, when its second choice was at least 10 points of winning chance worse
  miss        the opponent's mistake handed the mover a good chance, and this move let it slip
  best ... blunder   by how much winning chance the move gave away: up to 2, 5, 10, 20, then more

Winning chance is the Lichess formula already used for the grades. The bands follow
the expected-points bands chess.com publishes for its own reviews.
"""

import chess

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
BANDS = ((2, "excellent"), (5, "good"), (10, "inaccuracy"), (20, "mistake"))
GREAT_GAP = 10  # how much worse the second choice must be for the top move to count as the only good one
BRILLIANT_BELOW = 80  # no brilliancies when the mover was already this likely to win
MISS_FROM = 60  # the opponent's error must have lifted the mover's chance at least this high
MISS_DROP = 10


def band(drop: float, is_best: bool) -> str:
    if is_best:
        return "best"
    return next((name for limit, name in BANDS if drop <= limit), "blunder")


def sacrifices(board: chess.Board, move: chess.Move) -> bool:
    """Does the move leave the moved piece where it can be taken at a loss?"""
    piece = board.piece_at(move.from_square)
    if piece is None or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    captured = board.piece_at(move.to_square)
    if VALUES[piece.piece_type] - (VALUES[captured.piece_type] if captured else 0) <= 0:
        return False
    after = board.copy(stack=False)
    after.push(move)
    attackers = after.attackers(not piece.color, move.to_square)
    if not attackers:
        return False
    cheaper = any(VALUES[after.piece_type_at(square)] < VALUES[piece.piece_type] for square in attackers)
    defended = bool(after.attackers(piece.color, move.to_square))
    return cheaper or not defended


def label_moves(
    graded: list[dict], ucis: list[str], book_plies: int, second_gaps: dict[int, float], start: str = chess.STARTING_FEN
) -> list[str]:
    """One label per move.

    graded: each move's san, the engine's best san, and the mover's chance before and after.
    second_gaps: for some plies, how many points of winning chance the engine's second choice was worse.
    """
    board = chess.Board(start)
    bands, labels = [], []
    for ply, (move, uci) in enumerate(zip(graded, ucis)):
        played = chess.Move.from_uci(uci)
        drop = move["chance_before"] - move["chance_after"]
        is_best = move["san"] == move["best"]
        bands.append(band(drop, is_best))
        if ply < book_plies:
            label = "book"
        elif bands[-1] in ("best", "excellent") and move["chance_before"] < BRILLIANT_BELOW and sacrifices(board, played):
            label = "brilliant"
        elif is_best and second_gaps.get(ply, 0) >= GREAT_GAP and board.legal_moves.count() > 1:
            label = "great"
        elif ply and bands[-2] in ("mistake", "blunder") and move["chance_before"] >= MISS_FROM and drop >= MISS_DROP:
            label = "miss"
        else:
            label = bands[-1]
        labels.append(label)
        board.push(played)
    return labels
