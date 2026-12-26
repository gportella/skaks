# Where the search trees diverge

See the [structural follow-up](STRUCTURE.md) for node types, extensions, reductions and game tests.

The experiment compares Skaks 0.23.0 with Fast Root enabled and Sable 3.0.0.
Both use one thread, 128 MiB hash and the same 20 positions from
[`positions.fen`](../depth/positions.fen). Each position and depth starts
with a new game. These are measurements of search work. The engines
use different search depths, extensions, pruning rules and evaluations,
so this comparison cannot measure strength.

## Node counts

Skaks increments its node counter when entering negamax at depth zero,
then increments again on entry to quiescence. Sable enters quiescence
directly. The adjusted comparison subtracts one node only when Skaks
actually makes that transition. It leaves TT cutoffs, razoring and
recursive quiescence alone. No engine's UCI output was changed.

| Depth | Raw Skaks / Sable | Adjusted Skaks / Sable | Skaks growth | Sable growth |
|---:|---:|---:|---:|---:|
| 6 | 2.70 | 1.98 | — | — |
| 8 | 3.70 | 2.68 | 1.64 | 1.54 |
| 10 | 4.74 | 3.49 | 1.56 | 1.42 |
| 12 | 5.65 | 4.28 | 1.58 | 1.50 |

Each ratio is the median of paired ratios. Growth is the median square
root of adjusted cumulative nodes divided by the same count two plies
earlier. At depth 12 the 20 Skaks searches totaled 5,014,041 reported
nodes, including 1,327,440 duplicate entries. The adjusted total was
3,686,601 against Sable's 1,108,313. The default Skaks search without
Fast Root took 6,909,970 adjusted nodes. At depth 12 every instrumented
engine matched its corresponding unmodified build on move and raw nodes.

## Depth 12 diagnostics

| Metric | Skaks | Sable |
|---|---:|---:|
| First searched move among non-PV move cutoffs | 83.94% | 84.63% |
| Main-search TT hits per probe | 38.80% | 59.79% |
| Main-search TT cutoffs per probe | 8.24% | 8.94% |
| Horizon and quiescence hits per probe | 9.95% | 28.61% |
| Horizon and quiescence cutoffs per probe | 8.73% | 26.81% |
| LMR verification rate | 3.89% | 1.38% |
| LMR verification rate excluding position 14 | 1.41% | 1.39% |
| Adjusted nodes inside LMR or PVS retries | 52.71% | 48.79% |

Rates pool events across positions. Non-PV move cutoffs exclude singular
verification searches. Main TT probes have positive depth. The remainder
includes quiescence and horizon probes. Retry nodes count a nested
verification once, excluding the initial scout and aspiration restarts
as such. A verification may be essential to find the best move. These
shares do not estimate avoidable work.

Skaks found a mate in five at depth 12 in position 14. That position
accounts for 14,836 of 22,016 LMR verifications. Skaks verifies ties in
the mate score range. The exclusion above is a sensitivity check on
both engines using the same 19 positions. Across all 20, median retry
subtree shares were 47.96% and 38.07%.

Increasing Skaks hash to 512 MiB preserved all 20 node totals. At 32 MiB,
19 stayed identical. The leaf cutoff rate rounded to 8.73% at all three
sizes. Measure how often the same leaf position is reached again, how
often it was stored and whether its bound was usable before changing TT
replacement. Different search trees create different reuse opportunities.

Skaks keeps correction history in its worker and creates fresh ordering
tables and killers in each search. Sable retains and decays ordering history
while clearing search-local killers. In 12 game replays we searched White's
first ten turns after book at depth 10. An isolated Skaks variant held onto
ordering tables without decay between searches, clearing on new game.
All first turns matched on nodes. On 108 follow-up turns it used a median
2.0% fewer adjusted nodes, reduced nodes in 57 and changed 41 moves.
Both variants retained their TT and correction history.

## Reproduction

Use the local Sable checkout and offline Rust toolchain from the earlier
cuts experiment, a configured Ninja Release build, python-chess, fastchess,
the prior campaign PGN and the game opening book. Run from the repository
root. The scripts link disposable binaries in `build/tree`. The match
script refuses to overwrite an existing run.

```sh
cmake --build build/release --target skaks chess_engine_tests
python3 -B experiments/cuts/sable_stats.py --tree
python3 -B -m experiments.tree.skaks
build/tree/audit-tests
TREE_BETA=1 build/tree/audit-tests
python3 -B -m experiments.tree.measure
python3 -B -m experiments.tree.capacity
python3 -B experiments/tree/report.py
sh experiments/tree/play.sh
python3 -B experiments/depth/verify_match.py build/tree/retry
```

## PVS follow-up

Skaks re-searched 7,642 full-depth scouts with a wider window at depth
12. In 1,695 cases the scout had already reached the original beta.
Sable accepts those cutoffs. An experimental switch skipped the retry
for non-mate scores in that case, with no change to LMR verification.
Median adjusted nodes fell 6.6% with 13/20 smaller searches and six
changed moves. Both configurations passed 153 tests.

In a paired 0.5 + 0.005 match with one thread, 128 MiB hash and Fast
Root on both sides, the candidate scored 61 wins, 122 draws and 73
losses (47.66%). The logistic SPRT for 0 versus +20 Elo reached its
256-game cap at LLR −2.46 inside ±2.94. Keep the existing retry.
