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

import re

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


SAN = re.compile(r"^([NBRQK])?([a-h])?([1-8])?(x)?([a-h][1-8])(=[NBRQ])?[+#]?[!?]*$")


def ghost(board: chess.Board, san: str) -> dict | None:
    """Where a rejected move tried to go, and why it couldn't, for showing it as a ghost.

    Only the geometry is used: a piece of the right kind that lines up with the target.
    Returns None when no such piece exists, or for castling.
    """
    found = SAN.match(san.strip())
    if not found:
        return None
    letter, file, rank, takes, target, _promotion = found.groups()
    kind = chess.PIECE_SYMBOLS.index(letter.lower()) if letter else chess.PAWN
    to = chess.parse_square(target)
    sources = [
        square
        for square in board.pieces(kind, board.turn)
        if (file is None or chess.square_file(square) == "abcdefgh".index(file))
        and (rank is None or chess.square_rank(square) == int(rank) - 1)
        and reaches(kind, board.turn, square, to, bool(takes))
    ]
    if not sources:
        return None
    start = min(sources, key=lambda square: chess.square_distance(square, to))
    return {
        "san": san,
        "from": chess.square_name(start),
        "to": target,
        "piece": board.piece_at(start).symbol(),
        "reason": why(board, start, to, kind),
    }


def reaches(kind: int, color: bool, start: int, to: int, takes: bool) -> bool:
    files, ranks = chess.square_file(to) - chess.square_file(start), chess.square_rank(to) - chess.square_rank(start)
    if start == to:
        return False
    if kind == chess.KNIGHT:
        return {abs(files), abs(ranks)} == {1, 2}
    if kind == chess.KING:
        return max(abs(files), abs(ranks)) == 1
    straight, diagonal = files == 0 or ranks == 0, abs(files) == abs(ranks)
    if kind == chess.ROOK:
        return straight
    if kind == chess.BISHOP:
        return diagonal
    if kind == chess.QUEEN:
        return straight or diagonal
    forward = 1 if color == chess.WHITE else -1
    if takes:
        return abs(files) == 1 and ranks == forward
    home = 1 if color == chess.WHITE else 6
    return files == 0 and (ranks == forward or (ranks == 2 * forward and chess.square_rank(start) == home))


def why(board: chess.Board, start: int, to: int, kind: int) -> str:
    blockers = chess.SquareSet(chess.between(start, to)) & board.occupied
    if kind != chess.KNIGHT and blockers:
        square = min(blockers, key=lambda s: chess.square_distance(s, start))
        return f"the {chess.piece_name(board.piece_type_at(square))} on {chess.square_name(square)} is in the way"
    occupant = board.piece_at(to)
    if occupant and occupant.color == board.turn:
        return f"your own {chess.piece_name(occupant.piece_type)} is on {chess.square_name(to)}"
    if occupant and kind == chess.PAWN and chess.square_file(start) == chess.square_file(to):
        return f"{chess.square_name(to)} is taken"
    if board.is_pseudo_legal(chess.Move(start, to)):
        return "the king would be in check"
    return "not a legal move"
