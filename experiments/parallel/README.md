# Parallel search experiments

For current Lazy SMP results, see the [independent-root clock tests](../profile/README.md#independent-roots-in-clock-games). The experiments below describe the previous implementations.

The earlier split engine reuses worker threads, NNUE storage and a shared transposition table. The coordinator splits later moves among helpers. Each worker retains evaluation corrections between positions. A new game clears all correction tables. Replacing the worker pool also starts fresh tables. A search drains pending work before its evaluator and clock go out of scope.

The experimental patch gives each worker the full root position. Helpers stagger which iterative depths they search and share a transposition table. Only the coordinator controls the clock and reports the final move. The prototype still uses the task queue and does not add helper node counts to UCI output. Compare the designs at the same wall time.

## Run locally

Use Python 3.10 or later with python-chess. Run from the repository root with a release binary at `build/skaks`. The output files are created exclusively, so use fresh names on subsequent runs.

```sh
python3 experiments/parallel/ponder_stress.py build/skaks
python3 experiments/parallel/replay.py build/skaks build/one.jsonl --ms 80
python3 experiments/parallel/replay.py build/skaks build/pool.jsonl --threads 8 --ms 80
python3 experiments/parallel/replay.py build/skaks build/short.jsonl --nodes 10000
```

For the independent-search prototype, apply the patch in a separate checkout with the same build settings and NNUE files. Keep the default release for comparison.

```sh
git worktree add --detach ../skaks-independent 3b1b8fd
git -C ../skaks-independent apply experiments/parallel/independent.patch
cmake -S ../skaks-independent -B ../skaks-independent/build -DCMAKE_BUILD_TYPE=Release
cmake --build ../skaks-independent/build --target skaks
python3 experiments/parallel/replay.py ../skaks-independent/build/src/skaks build/independent.jsonl --threads 8 --ms 80
python3 experiments/parallel/replay.py build/skaks build/choices.jsonl --compare build/pool.jsonl build/independent.jsonl --nodes 10000
```

The comparison re-searches each proposed move independently when the two engines disagree. Scores are viewed from the original side to move. Ties retain the second engine's move. The reference label is used only for scoring. This experiment uses additional computing time and cannot establish equal-time playing strength.

## What to measure

The 130 positions come from previous Skaks losses. Each row preserves the move history, the original move played and Stockfish 18's preferred move at 150,000 nodes. The sample deliberately overrepresents mistakes. Other moves can also be good. Test strength separately in paired games.

| Single-thread budget | Reference moves | Repeated original moves |
|---|---:|---:|
| 10,000 nodes | 51 | 34 |
| 100,000 nodes | 76 | 6 |
| 500,000 nodes | 85 | 3 |

At 500,000 nodes, 22 of the 34 original errors repeated at 10,000 nodes became reference moves. Nine became other choices. This leaves room for better allocation of search time.

| 80 ms per position, 128 MiB hash | Reference moves | Repeated original moves |
|---|---:|---:|
| Single thread | 76 | 6 |
| Eight threads splitting moves | 78 | 4 |
| Eight independent searches | 85 | 3 |

Compared with splitting moves, independent search gained 17 reference matches and lost 10. Timing and shared table updates can vary between runs. The 60-cycle stress test exercises cancellation, ponder hits, thread count changes, new games and quitting during an active search.

## Eight-thread match

Fastchess played the persistent pool against cfc580b at 0.5 seconds plus 5 ms, 100 ms timeout allowance, 128 MiB hash, one game at a time. Each of 128 openings from 8moves_v3 was played in both colors with 16 book plies, seed 712483. The pool scored 96 wins, 77 losses and 83 draws (53.71%). Omitting both games of the previous engine's one time forfeit gives 95 wins, 77 losses and 82 draws (53.54%). The logistic SPRT comparing 0 to +20 Elo ended at the game cap with LLR +1.55, below the +2.94 decision threshold.

The independent-search prototype then played the persistent pool under the same conditions with 96 new pairs, seed 726341. It scored 77 wins, 57 losses and 58 draws (55.21%). All 192 games ended normally. The SPRT finished inconclusive at LLR +1.25. Independent search remains an experiment.

The two eight-thread replays disagreed on 40 of 130 positions. Rechecking each proposed move with a separate 10,000-node search raised reference agreement from 85 to 86, gaining six positions and losing five. Spending 50,000 nodes per child reduced agreement to 81. Both budgets repeated three original moves. A blanket second search on every disagreement showed little benefit for its cost.

### Follow-up under load

A repeat with seed 840327, a 160-pair cap and the same match settings crossed the lower SPRT boundary after 66 pairs. Independent search scored 34 wins, 65 losses and 33 draws (38.26%, LLR −2.95). Removing the pair containing its time loss leaves 34 wins, 63 losses and 33 draws (38.85%). The machine also ran compilation and [single-thread search experiments](../search_lab/README.md) during this match. The result rejects the +20 Elo hypothesis under these conditions. The change in load makes the two matches difficult to compare directly.

After the other experiments stopped, a fixed-length replay of those 66 pairs gave independent search 55 wins, 46 losses and 31 draws (53.41%, estimated +24 ±50 Elo). Both PGNs were checked for identical first 16 plies and color assignments in every game. Three games recorded unusually long elapsed times and ended on time, two losses for independent and one for the pool. Excluding all three affected opening pairs gives 53.57% over 126 games. The replay reused the openings selected by the stopped match. It cannot isolate the effect of machine load or establish a strength gain. Keep the persistent pool as the default.
