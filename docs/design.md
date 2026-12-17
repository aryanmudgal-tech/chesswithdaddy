# Chess With Daddy: design

Two language models play one real game of chess. You watch it live in a browser.

## Players

| Name    | Model             | Price per 1M tokens (input / output) |
|---------|-------------------|--------------------------------------|
| `fable` | `claude-fable-5-2`| $8 / $40                             |
| `astra` | `gpt-6.3-astra`   | $8 / $40                             |

Both play at `high` effort by default. The two companies use the same names for
their levels but set them separately, so the same name doesn't mean the same
amount of thinking. Each move saves its time, tokens and cost, so you can compare
those too.

Game 1: Fable is White, Astra is Black. Game 2 swaps them with a flag.

## Rules

- The referee is plain code (`python-chess`). No model judges the game.
- Both models get the same prompt: the position, the moves so far, and the plan
  they wrote for themselves last turn. No list of legal moves and no engine help.
- An illegal or unreadable move gets a warning. The third bad try in one turn
  forfeits the game.
- Checkmate, stalemate, insufficient material, threefold repetition and the
  fifty-move rule end the game. Draws are called automatically.
- A model may resign.

## When something breaks

A network error, a refusal or a cut-off answer is never a chess mistake, so it
never forfeits. The call is retried, then the game pauses and can be resumed.

If a model refuses, no other model steps in for it. That would make the result
meaningless.

## Money

- Every call's cost is worked out from the token counts the API returns.
- The game pauses before the next call once spending reaches the limit
  ($100 by default). One call can cost up to about $5, so the total can pass the
  limit by that much.

## Parts

| File                 | Job                                                     |
|----------------------|---------------------------------------------------------|
| `chessmatch/config.py`  | Model names, prices and defaults                     |
| `chessmatch/referee.py` | Board, move checking, results                        |
| `chessmatch/prompts.py` | What a model is told each turn                       |
| `chessmatch/record.py`  | Saves and loads a game (`.json` and `.pgn`)          |
| `chessmatch/players/`   | One file per provider, plus a free practice player   |
| `chessmatch/match.py`   | The game loop: ask, check, retry, save, stop         |
| `chessmatch/server.py`  | Local web server for the live viewer                 |
| `chessmatch/web/`       | The viewer page                                      |
| `play.py`            | The command you run                                     |

The game saves after every move, so a crash loses at most one move.
