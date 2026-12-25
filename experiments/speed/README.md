# Time to the first eight depths

## Where the gap opens

On this Apple Silicon machine, using one thread and 32 MiB hash per engine, we measured elapsed wall time from writing the UCI go command to receiving the first info line for each completed depth. This includes startup of a search and pipe latency. It excludes loading networks, setting the position and clearing the hash. Both engines were warmed up. Each of the 20 opening exits was searched twice in opposite orders. Skaks uses the capture safeguard and increased quiet move limit in both the control and release.

| Depth | Skaks control ms | Stockfish 18 ms | Skaks reported nodes | Stockfish reported nodes |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.185 | 0.222 | 87 | 51 |
| 3 | 1.729 | 0.366 | 3,417 | 213 |
| 5 | 7.167 | 1.144 | 12,974 | 906 |
| 6 | 13.469 | 1.947 | 22,864 | 1,751 |
| 8 | 39.639 | 5.412 | 67,122 | 4,549 |

These are separate medians. Depth and node definitions vary. Skaks counts both the negamax horizon and entry to quiescence. The [budget analysis](../budget/README.md) measured the duplicate count at about 30% through depth eight. It cannot explain the entire wall time gap.

Two relevant differences are visible in the bundled [Stockfish search](../../sf_nnue/stockfish18/src/search.cpp). It reuses the unadjusted evaluation from the transposition table before applying corrections. It also tests later root moves with a narrow window before spending a full PV search on them. Skaks normally gives later root moves a wide window and PV safeguards. This makes some alternatives expensive to reject.

## Evaluation reuse

The local release now caches the converted, White-relative network score in the Stockfish 18 adapter. The cache uses 16,384 direct-mapped slots, 256 KiB per adapter on this build. Each lookup checks the full position key and exact halfmove clock. The network is loaded once. Entries can safely outlive one search under this model. Workers have separate adapters. History adjustments, search bounds and mate scores remain outside the cache.

An instrumented run recomputed every hit on the 20 exits plus warmup. There were 160,455 hits among 809,352 requests (19.8%) and zero score mismatches. The release regression test checks the same piece placement at different halfmove clocks.

For the final timing comparison we interleaved two live engines on 40 opening exits, randomized position order and reversed which engine went first on alternate rounds. Each position was measured four times. Every completed iteration and final best move matched the original, including nodes, score, selective depth and PV. We calculated the median percentage time saving per position and then the median across positions. Intervals use 10,000 bootstrap resamples of the 40 positions. The two time columns are separate sample medians.

| Depth | Control ms | Release ms | Paired time saving | 95% interval |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0.200 | 0.201 | −0.4% | −2.8 to +1.0% |
| 3 | 1.939 | 1.883 | 2.0% | 0.6–3.8% |
| 5 | 8.175 | 6.986 | 15.9% | 13.9–17.2% |
| 6 | 14.442 | 12.150 | 15.8% | 13.6–16.8% |
| 8 | 39.755 | 35.389 | 10.1% | 9.1–11.7% |

## Search experiments

The early scout experiment uses root PVS through depth five when the window is suitable and the root is outside check and retry. A separate experiment skips low-history late quiet moves at the final ply in these early iterations. The comparison uses the uncached adapter on both sides.

| Setting | Median ms to depth 5 | Median ms to depth 8 | W / D / L against control, 12k nodes |
| --- | ---: | ---: | --- |
| Control | 7.167 | 39.639 | — |
| Early root scouts | 2.478 | 30.552 | 29 / 39 / 32 |
| Last-ply pruning | 6.888 | 37.029 | Untested |
| Both | 2.004 | 30.965 | 26 / 35 / 39 |

Some work was postponed until depth six. These variants changed decisions and did not show a game gain in the screens. They remain experimental.

## Timed games

At 1 s + 10 ms, one thread and 32 MiB hash per side, the cached release scored 26 wins, 40 draws and 34 losses against the frozen control. The score was 46% with a 39–53% paired 95% bootstrap interval. There were no time forfeits. During the first ten moves per side after book, median time was 49 ms for both. Median nodes rose from 75,287 to 83,089 and median completed depth from eight to nine. The match does not establish a strength gain.

## Reproduction

Run from the root with a Ninja release, python-chess, Stockfish 18 and Fastchess. The book files come from the earlier drive and decisions studies. Use fresh output names. Run the timing steps without other heavy jobs.

```sh
python3 experiments/speed/build.py
python3 experiments/speed/bench.py screen 2 base release off quick narrow both stockfish
python3 experiments/speed/bench.py instrument 1 hits
python3 experiments/speed/paired.py final release 4
python3 experiments/speed/report.py
sh experiments/speed/play.sh quick 12000
sh experiments/speed/play.sh both 12000
sh experiments/speed/clock.sh
python3 experiments/budget/report.py speed/clock
```
