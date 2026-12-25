# Search history experiments

These are isolated builds of the working release. Run from the repository root with the release Ninja build and game sets used by the cuts, drive and budget experiments. Use Python with python-chess.

```sh
python3 -B experiments/learning/build.py
python3 -B -m experiments.learning.verify
python3 -B experiments/learning/indexes.py
python3 -B experiments/learning/build.py --audit
python3 -B -m experiments.learning.audit
for v in keys alpha keep signed; do sh experiments/learning/play.sh "$v"; done
sh experiments/learning/play.sh alpha confirm
```

The trial with switches off matched the release's depth-8 move and node count on 12 cold positions. The four settings each passed 148 tests. Keeping ordering changed no cold results and resetting the game restored the original search after warm searches.

| Single change | W / D / L | Score | LLR |
| --- | --- | ---: | ---: |
| Piece-aware correction keys | 40 / 42 / 38 | 50.83% | −0.14 |
| Reward only improvements over alpha | 41 / 48 / 31 | 54.17% | +0.59 |
| Keep ordering across turns | 41 / 47 / 32 | 53.75% | +0.55 |
| Signed cutoff history | 30 / 59 / 31 | 49.58% | −0.44 |

Each comparison used the same 60 opening pairs with colors reversed, 0.5 seconds plus 5 ms, one thread and 32 MiB hash per side. Fastchess used a 100 ms timeout allowance and six games at once. All four logistic SPRTs for 0 versus +20 Elo hit their caps inside ±2.94. One game reached adjudication in the persistence screen. The PGN scores matched the logs and there were no time losses.

## What changed

- Across 500 book exits, 475 distinct pawn structures mapped to 250 slots with the old hash and 469 with Zobrist keys. For 495 nonpawn layouts the counts were 322 and 490. This measures aliasing in a sample, not the live hit rate. The trial recomputes the pawn key on demand.
- Over ten consecutive turns in each of ten games at depth 8, 166,865 of 315,351 quiet reward events did not beat alpha. Of those, 78,050 were first results. The alpha filter removed all such events, leaving 151,517 rewards in the changed search tree. A fail-low can still identify a useful move, so this needs game testing.
- Persistence copies the coordinator's tables in and out of search and resets them on new game. These are single-thread trials. Signed cutoff updates use the existing switch. No trial changes the color or piece dimensions of history.

## Confirmation

The top screen result (alpha-only rewards) played the original control with the same clock on fresh openings from the budget confirmation book. The SPRT accepted H0 at 188 complete pairs with 109 wins, 138 draws and 129 losses (47.34%, LLR −3.03). The PGN check found no overlapping opening with the screen, one adjudication and no time losses among those pairs. Background load varied. This rejects the +20 Elo target under these conditions and does not establish that the rule loses a specific amount of Elo. Keep the existing default.
