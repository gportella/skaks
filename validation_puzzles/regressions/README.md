# Search regression positions

The Stockfish 2950 suite contains nine positions from losses by Skaks in a
50-game match against Stockfish 18 with UCI_LimitStrength enabled and UCI_Elo
set to 2950. Each engine had one thread, 16 MiB hash, two seconds per game
and a 20 ms increment. The opening seed was 975312 for 8moves_v3, with
16 book plies and colors reversed for the second game of each pair.

Each ID records the opening round and the ply of the decision. The comment
records the move played by Skaks. The best move field records a preferred
alternative, which may be one of several good moves.

Stockfish 18 at full strength and Reckless first searched each position
at 12,000 nodes. Both had to prefer the same alternative and judge the
played move at least 80 centipawns worse in separate child searches.
We limited this screen to positions with an absolute Stockfish root score
below 150 centipawns. At 100,000 nodes per child both judges still had to
prefer the alternative by at least 80 centipawns and score it at least
−100 from the original side's perspective.

Use this small, selected sample to inspect specific search decisions.
Keep it separate from the general puzzle suite and strength estimates.

```sh
python3 scripts/compare_root_search.py build/skaks \
  --suite validation_puzzles/regressions/stockfish2950.epd \
  --variant both --nodes 50000
```
