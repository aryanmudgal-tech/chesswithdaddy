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
    """Does the move leave the moved piece where it can be taken at a loss?

    A piece only counts as given up if the opponent can legally take it and the
    mover can't at once win back at least as much, for example by taking a queen.
    """
    piece = board.piece_at(move.from_square)
    if piece is None or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    captured = board.piece_at(move.to_square)
    gained = VALUES[captured.piece_type] if captured else 0
    if VALUES[piece.piece_type] - gained <= 0:
        return False
    after = board.copy(stack=False)
    after.push(move)
    attackers = after.attackers(not piece.color, move.to_square)
    cheaper = any(VALUES[after.piece_type_at(square)] < VALUES[piece.piece_type] for square in attackers)
    defended = bool(after.attackers(piece.color, move.to_square))
    if not attackers or not (cheaper or not defended):
        return False
    takes = [reply for reply in after.legal_moves if reply.to_square == move.to_square]
    return any(gained - VALUES[piece.piece_type] + best_capture(after, reply) < 0 for reply in takes)


def best_capture(board: chess.Board, reply: chess.Move) -> int:
    """After the opponent plays reply, the most the mover can take back in one move."""
    after = board.copy(stack=False)
    after.push(reply)
    values = [VALUES[after.piece_type_at(m.to_square)] for m in after.legal_moves if after.piece_type_at(m.to_square)]
    return max(values, default=0)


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
        elif (is_best and second_gaps.get(ply, 0) >= GREAT_GAP and board.legal_moves.count() > 1
              and not obvious_capture(board, played)):
            label = "great"
        elif ply and bands[-2] in ("mistake", "blunder") and move["chance_before"] >= MISS_FROM and drop >= MISS_DROP:
            label = "miss"
        else:
            label = bands[-1]
        labels.append(label)
        board.push(played)
    return labels


def obvious_capture(board: chess.Board, move: chess.Move) -> bool:
    """Taking back on the square just captured on, or taking a piece worth more than the taker.

    These can be the only good move without being hard to find, so they are never called great.
    """
    if not board.is_capture(move) or board.is_en_passant(move):
        return False
    last = board.peek() if board.move_stack else None
    if last and last.to_square == move.to_square and board.piece_at(move.to_square) is not None:
        before = board.copy()
        before.pop()
        if before.piece_at(move.to_square) is not None:  # the last move was a capture there too
            return True
    return VALUES[board.piece_type_at(move.to_square)] > VALUES[board.piece_type_at(move.from_square)]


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


# The video: how long each scene lasts, in seconds.

HOOK = 3.5
BOOK = 0.2
SLOW, SLOW_KEY = 0.8, 2.0
FAST, FAST_KEY = 0.2, 1.4
BLOOPER = 2.0
LAST_HOLD = 1.0
REVIEW = 10.0
ERRORS = ("inaccuracy", "mistake", "blunder", "miss")
TURNING_POINTS = ("mistake", "blunder", "miss", "great", "brilliant")
COSTLY = 1.0  # dollars: a move this dear is held on screen too
DOES = {"inaccuracy": "plays an inaccuracy", "mistake": "makes a mistake", "blunder": "blunders",
        "miss": "misses the punishment"}
SLOW_AFTER_LAST_ERROR = 6  # plies
FULL_NAMES = {"fable": "Claude Fable 5.2", "astra": "GPT-6.3 Astra"}


def slow_until(moves: list[dict], book_plies: int) -> int:
    """The last ply shown slowly: three full moves after the last real error."""
    errors = [ply for ply, move in enumerate(moves) if ply >= book_plies and move["label"] in ERRORS[1:]]
    return (errors[-1] if errors else book_plies + 4) + SLOW_AFTER_LAST_ERROR


def build_timeline(moves: list[dict], book_plies: int) -> list[dict]:
    """Every scene of the video with its start and end, back to back from zero."""
    timeline = [{"kind": "hook", "start": 0.0, "end": HOOK}]
    now, last_slow = HOOK, slow_until(moves, book_plies)

    def add(kind, length, **details):
        nonlocal now
        timeline.append({"kind": kind, "start": round(now, 3), "end": round(now + length, 3), **details})
        now += length

    for ply, move in enumerate(moves):
        if move.get("ghost"):
            add("blooper", BLOOPER, ply=ply)
        if ply < book_plies:
            pace, key, length = "book", False, BOOK
        elif ply <= last_slow:
            pace = "slow"
            key = move["label"] in TURNING_POINTS or move["cost"] >= COSTLY
            length = SLOW_KEY if key else SLOW
        else:
            pace = "fast"
            key = "=" in move["san"] or "#" in move["san"]
            length = FAST_KEY if key else FAST
        if ply == len(moves) - 1:
            length += LAST_HOLD
        add("move", length, ply=ply, pace=pace, key=key)
    add("review", REVIEW)
    return timeline


def slides(board: chess.Board, move: chess.Move) -> list[list[str]]:
    """The pieces that travel during a move: one, or the king and rook when castling."""
    paths = [[chess.square_name(move.from_square), chess.square_name(move.to_square)]]
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        kingside = chess.square_file(move.to_square) > chess.square_file(move.from_square)
        rook = (7, 5) if kingside else (0, 3)
        paths.append([chess.square_name(chess.square(rook[0], rank)), chess.square_name(chess.square(rook[1], rank))])
    return paths


def build_review(record, grades: dict, labels: list[str], book_plies: int, ghosts: dict[int, dict]) -> dict:
    """Everything the video draws, in one plain dictionary."""
    from chessmatch.match import player_names

    board = chess.Board()
    moves = []
    for ply, (move, grade, label) in enumerate(zip(record.moves, grades["moves"], labels)):
        played = chess.Move.from_uci(move.uci)
        mover_chance = grade["chance_after"]
        moves.append({
            "ply": ply,
            "number": f"{ply // 2 + 1}{'.' if move.side == 'white' else '...'}",
            "side": move.side,
            "san": move.san,
            "uci": move.uci,
            "fen_before": board.fen(),
            "slides": slides(board, played),
            "fen": move.fen,
            "label": label,
            "eval": grade["after"],
            "white_chance": mover_chance if move.side == "white" else round(100 - mover_chance, 1),
            "cost": move.cost,
            "seconds": move.seconds,
            "tokens": move.output_tokens,
            "ghost": ghosts.get(ply),
        })
        board.push(played)

    sides = ("white", "black")
    counts = {side: {} for side in sides}
    for move in moves:
        counts[move["side"]][move["label"]] = counts[move["side"]].get(move["label"], 0) + 1
    timeline = build_timeline(moves, book_plies)
    return {
        "game": record.id,
        "names": player_names(record),
        "full_names": {side: FULL_NAMES.get(getattr(record, side), player_names(record)[side]) for side in sides},
        "result": {"score": record.score, "winner": record.winner, "reason": record.reason},
        "played": record.started[:10],
        "engine": grades.get("engine", {}),
        "book_plies": book_plies,
        "start_white_chance": grades["moves"][0]["chance_before"] if moves else 50.0,  # White always moves first
        "moves": moves,
        "totals": {side: {"cost": record.cost[side], "seconds": record.seconds[side], "tokens": record.tokens[side]}
                   for side in sides},
        "counts": counts,
        "accuracy": {side: grades["summary"][side]["accuracy"] for side in sides},
        "wasted": {side: round(sum(m["cost"] for m in moves if m["side"] == side and m["label"] in ("blunder", "miss")), 2)
                   for side in sides},
        "captions": captions(moves, timeline, book_plies, record.winner, player_names(record)),
        "timeline": timeline,
        "duration": timeline[-1]["end"],
    }


def captions(moves, timeline, book_plies, winner, names) -> list[dict]:
    spans = {e["ply"]: e for e in timeline if e["kind"] == "move"}
    found = []
    if book_plies:
        found.append({"text": f"{book_plies // 2} moves of grandmaster theory",
                      "start": spans[0]["start"], "end": spans[book_plies - 1]["end"]})
    slow = [e for e in timeline if e.get("pace") == "slow"]
    if slow:
        found.append({"text": "Out of the book", "start": slow[0]["start"], "end": slow[0]["end"]})
    for event in slow:
        move = moves[event["ply"]]
        if move["label"] in ERRORS and move["cost"] >= COSTLY:
            minutes = round(move["seconds"] / 60)
            found.append({"text": f"{names[move['side']]} thinks for {minutes} minutes, spends ${move['cost']:.2f}, "
                                  f"and {DOES[move['label']]}",
                          "start": event["start"], "end": event["end"]})
    fast = [e for e in timeline if e.get("pace") == "fast"]
    if fast and winner:
        clean = all(moves[e["ply"]]["label"] not in ERRORS for e in fast if moves[e["ply"]]["side"] == winner)
        if clean:
            found.append({"text": f"{names[winner]} makes no mistakes from here",
                          "start": fast[0]["start"], "end": fast[-1]["end"]})
    return found
