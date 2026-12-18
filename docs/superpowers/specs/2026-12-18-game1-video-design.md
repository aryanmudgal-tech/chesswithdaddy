# Game 1 video for X: design

A square, silent clip of about 70 seconds that replays game 1 (Fable 5.2 as White
against Astra 6.3 as Black). Every move gets a review label, and every move shows
what it cost and how long the model thought about it.

## Format

- 1080 × 1080, 30 frames a second, H.264 MP4 (`yuv420p`) with no audio track.
- About 70 seconds, well under X's 2 minute 20 second limit.
- A PNG still of the closing review card, for use as a separate image in the post.

## Storyboard

| Time | Part | What happens |
|---|---|---|
| 0–4 s | Hook | "Claude Fable 5.2 vs GPT-6.3 Astra. No engine, no hints. Every move graded, every move priced." |
| 4–13 s | Opening, moves 1–17 | Fast, with Book badges. Caption: 17 moves of grandmaster theory. |
| 13–43 s | Middlegame, moves 18–28 | Slow. Each move: badge, evaluation bar, time and cost. The six turning points (18.axb3, 23.Qd3, 23...Nc5, 24...Rxc5, 25.Ne2, 25...Rxc4+) hold for about 2.5 s with a callout such as "23.Qd3: 11 min, $2.43, Blunder". Blooper 1 at 23...: a ghost pawn tries e5–e4 into an occupied square, a "Rejected" mark appears, then Nc5 is played. |
| 43–58 s | Endgame, moves 29–56 | Fast, slowing for 42.b8=Q+, 50.c8=Q and 56.Qh7#. Blooper 2 at 52.: a ghost rook tries d5–d3 through the bishop on d4, then Qa3 is played. |
| 58–70 s | Review card | Accuracy and a count of each label per side. Total cost, thinking time and tokens. Money spent on blunders. An evaluation graph across the game with each move's cost drawn as a bar underneath it. |

Throughout, each side's name sits by its edge of the board with a running total
of dollars spent and thinking time.

## Labels

Every label comes from data already saved or computed once and saved.

| Label | Symbol | Rule |
|---|---|---|
| Book | book mark | The move appears in at least 5 master games in Lichess's masters database at that position, and every earlier move did too. |
| Brilliant | !! | Best or Excellent, gives up material (see below), and the mover's winning chance before the move was under 80. |
| Great | ! | Best, and Stockfish's second choice is at least 10 points of winning chance worse. |
| Best | ★ | The move is Stockfish's top choice. |
| Excellent | | Lowers the mover's winning chance by up to 2 points. |
| Good | | Up to 5 points. |
| Inaccuracy | ?! | Up to 10 points. |
| Mistake | ? | Up to 20 points. |
| Blunder | ?? | Over 20 points. |
| Miss | ✕ | The opponent's previous move was a Mistake or Blunder, it lifted the mover's winning chance to at least 60, and this move drops at least 10 points. Replaces Inaccuracy, Mistake or Blunder. |

Order of precedence: Book, then Brilliant, Great, Miss, and finally the band by
lost winning chance (Best when it was Stockfish's top move).

"Gives up material" means the moved piece can be taken by a cheaper piece, or can
be taken and isn't defended, after the move. Captures that win back as much as
they give don't count.

Winning chance uses the same Lichess formula as `games/grades/report.md`, so the
grades and the labels agree on the numbers. The bands follow chess.com's published
expected-points bands, so the counts can differ slightly from the Lichess-style
report, where a blunder starts at 15 points.

The badges are our own design with standard annotation symbols. They are not
chess.com's icons, colours or wording beyond the label names themselves.

## Look

The video builds on the live viewer: green vinyl board (`#3d7b5a` / `#eef0e1`),
navy ink (`#17264a`), canary scoresheet (`#f9eca0`), flag red (`#c2281d`), Avenir
Next for text. Badge colours are chosen for this video and must stay readable on
both board colours.

## Parts

| Part | Job |
|---|---|
| `chessmatch/book.py` | Ask Lichess's masters database which moves of a game are book. Sends only the moves. Saves the answer to `games/review/<id>.book.json` so it is asked once. |
| `chessmatch/review.py` | Turn a game record, its grades, its book length and a second-choice evaluation per position into one label per move. Pure functions, unit tested. Also builds the timeline data the video reads. |
| `review.py` (command) | Runs the second Stockfish pass (two lines per position), the book lookup and the labelling, then writes `games/review/<id>.json`. |
| `video/` | `index.html`, `video.css`, `video.js`. Draws the frame for any time `t`, with no timers of its own, so every render is identical. Also plays in real time with a scrubber for previewing. |
| `make_video.py` | Serves the page, drives the installed Chrome through Playwright, captures every frame, pipes them to ffmpeg, and writes `media/game1.mp4` and `media/game1-review.png`. |

## Checks

- Unit tests for every label rule, the book cut-off, and the timeline timings.
- Screenshots of the key frames (hook, a book move, 23.Qd3, each blooper, the
  mate, the review card) looked at before the full render.
- `ffprobe` confirms the final file's size, length, resolution and codec.

## Not in this version

Sound, a game 2 video (the same tools will make it), and the text of the post.
