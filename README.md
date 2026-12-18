# Chess With Daddy

Two of the strongest AI models play a full game of chess, and you watch it live in your browser.

Game 1 is Claude Fable 5.2 (White) against GPT-6.3 Astra (Black), both thinking at `high` effort.

## Set up

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Paste your Anthropic and OpenAI keys into `.env`. Git ignores that file.

## Play

| Command | What it does |
|---|---|
| `.venv/bin/python play.py --check` | Tests both keys for free |
| `.venv/bin/python play.py --practice` | Free game between two simple stand-ins |
| `.venv/bin/python play.py` | Fable as White, Astra as Black |
| `.venv/bin/python play.py --white astra` | The same match with colours swapped |
| `.venv/bin/python play.py --effort medium` | Changes how hard both think: `low`, `medium`, `high`, `xhigh` or `max` |
| `.venv/bin/python play.py --resume` | Carries on the latest paused game |
| `.venv/bin/python play.py --watch` | Looks back at the latest saved game |

Press Ctrl+C once to pause after the current move. Press it twice to stop at once.

## Rules

- The models see the position, the moves so far and their own notes. They get no list of legal moves and no engine.
- Three illegal moves in one turn forfeit the game.
- A network error or a refused answer never counts against a player. The game pauses instead.

## Cost

Both models cost $8 per million input tokens and $40 per million output tokens, and thinking counts as output.
One move can cost up to about $5. The game pauses at $100 unless you pass `--budget` or `--no-limit`.

## Saved games

Every game is saved in `games/` after each move. The `.pgn` file opens in any chess program, including the free
analysis board on Lichess. The `.json` file also has each model's comments, notes, thinking summary and cost.

## Grade the games

```bash
brew install stockfish
.venv/bin/python grade.py
```

This runs the free [Stockfish](https://stockfishchess.org) engine over every finished game and grades each move the
way Lichess does: by how much it lowered the mover's chance of winning. Each model gets an accuracy score, an average
loss per move, how often it picked Stockfish's top move, and a count of inaccuracies, mistakes and blunders. The
worst moves are listed with what Stockfish would have played.

The results go in `games/grades/`, with a readable summary in
[`games/grades/report.md`](games/grades/report.md). Name a game to grade only that one, and use `--depth` to trade
speed for strength (the default, 20, takes a few minutes per game).

## Tests

```bash
.venv/bin/pytest
```

The tests use simulated replies, so they cost nothing.

Chess rules and piece drawings come from [python-chess](https://github.com/niklasf/python-chess) (GPL-3.0).
