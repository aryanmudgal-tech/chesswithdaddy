# Engine grades

Every move was graded by Stockfish 19 at depth 20. A move is judged by how much it lowered the mover's chance of winning, using Lichess's formulas: a drop of 5 points is an inaccuracy, 10 a mistake and 15 a blunder. Evaluations are in pawns, from White's side. Average loss is in centipawns (hundredths of a pawn), with anything past ten pawns counted as ten.

## Each model across all games

| Player | Moves | Accuracy | Average loss | Engine's top choice | Inaccuracies | Mistakes | Blunders |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fable 5.2 | 84 | 94.3% | 38 | 70% | 1 | 0 | 5 |
| Astra 6.3 | 84 | 92.8% | 34 | 57% | 3 | 2 | 4 |

## Game 1: Fable 5.2 (White) vs Astra 6.3 (Black)

Result: 1-0 by checkmate.

| Player | Moves | Accuracy | Average loss | Engine's top choice | Inaccuracies | Mistakes | Blunders |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fable 5.2 (White) | 56 | 94.7% | 34 | 80% | 0 | 0 | 3 |
| Astra 6.3 (Black) | 55 | 90.8% | 46 | 45% | 3 | 1 | 4 |

- **18.axb3** by Fable 5.2, a blunder: +1.52 to -1.05. The engine preferred Nc1.
- **19...Qa1+** by Astra 6.3, a mistake: -0.53 to +1.09. The engine preferred Nc7.
- **21...d5** by Astra 6.3, a blunder: +1.33 to +3.96. The engine preferred Bd8.
- **23.Qd3** by Fable 5.2, a blunder: +4.46 to -4.34. The engine preferred f6.
- **23...Nc5** by Astra 6.3, a blunder: -4.34 to +0.45. The engine preferred Rfd8.
- **24...Rxc5** by Astra 6.3, a blunder: +0.55 to +6.29. The engine preferred Nxc4.
- **25.Ne2** by Fable 5.2, a blunder: +6.29 to +0.00. The engine preferred f6.
- **25...Rxc4+** by Astra 6.3, a blunder: +0.00 to +2.50. The engine preferred Qa8.

## Game 2: Astra 6.3 (White) vs Fable 5.2 (Black)

Result: 1-0 by checkmate.

| Player | Moves | Accuracy | Average loss | Engine's top choice | Inaccuracies | Mistakes | Blunders |
|---|---:|---:|---:|---:|---:|---:|---:|
| Astra 6.3 (White) | 29 | 96.7% | 11 | 79% | 0 | 1 | 0 |
| Fable 5.2 (Black) | 28 | 93.3% | 44 | 50% | 1 | 0 | 2 |

- **22...Bb6** by Fable 5.2, a blunder: +0.23 to +2.02. The engine preferred Rab8.
- **23.Bxb5** by Astra 6.3, a mistake: +2.02 to +0.47. The engine preferred Rxc8+.
- **24...Bxb5** by Fable 5.2, a blunder: +0.43 to +6.71. The engine preferred Bxe3.
