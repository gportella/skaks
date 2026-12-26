# Apple silicon search profile

The original Release binary ran the six-position bench at depth 16 with
one thread, no opening book and the default three iterations. Xcode
Command Line Tools did not include xctrace. macOS sample recorded the
process at 1 ms intervals. The first unprofiled run overlapped part of
the capture. Both runs searched 90,903,049 nodes. Their elapsed times
are unsuitable for a speed comparison.

| Approximate category | Exclusive Skaks samples | Share |
|---|---:|---:|
| Stockfish evaluation and score cache | 27,623 | 60.55% |
| Search including quiescence | 5,668 | 12.42% |
| Ordering and exchange evaluation | 4,061 | 8.90% |
| Adapter and Stockfish position | 3,842 | 8.42% |
| Move generation and legality | 2,307 | 5.06% |
| Transposition table | 860 | 1.89% |
| Board make, undo and hash | 725 | 1.59% |
| Other | 536 | 1.17% |

The denominator is 45,622 samples in the top-of-stack summary attributed
to the executable. Sample omits small counts and inlining affects function
attribution. These percentages do not isolate hardware stalls or memory
latency. The two largest symbols were the large network's threat update
(8,581) and HalfKAv2 evaluate_side (7,503).

## Timing

We changed only NNUE accumulator code in the initial trials. At depth 11,
20 positions, three passes per screen, one thread and 32 MiB hash, prefetch
increased total time by 0.86%. Unrolling the fused vector loop by 4, 8 and
16 cut total time by 1.19%, 1.15% and 1.31% respectively. The differences
among unroll factors are too small to establish an optimum. The selected
16-way hint is limited to Apple arm64 Clang NEON builds.

Validation used 80 other positions and two passes, reversing engine order
per position between passes. Each search begins with ucinewgame. The
measurement includes UCI turnaround through bestmove and excludes startup
and reset. The first rebuild with the unroll change and benchmark reset
ran faster on 63/80 positions, with 0.93% lower total time. The instrumented
benchmark also counts noisy move generation, evasions and quiet candidates
in quiescence. From startpos at depth 9 the number of measured calls rose
from 13,586 to 20,028 with the same 61,364 search nodes.

Final Release including the expanded timers was faster in 65/80 positions
with 1.01% less total elapsed time and a 0.74% median time reduction.
The two validation runs use the same positions. All paired searches
matched bestmove, full PV, score and node count. The timing tests used
normal UCI settings with counters off. These results concern speed only.

## Reproduction

Use a Release Ninja build, python-chess, and the original 100-position
match PGN at build/drive/combined-sable/games.pgn. The script can rebuild
a reference without the loop pragma from the new source. For the original
profile use the pre-change binary or pass --perf-warm-history on the new
build to reproduce the correction history policy.

```sh
mkdir -p build/cpuprofile
build/release/src/skaks --perf --perf-suite bench --depth 16 --threads 1 --no-polyglot --perf-warm-history &
pid=$!
sample "$pid" 300 1 -file build/cpuprofile/skaks.sample.txt
wait "$pid"
python3 experiments/cpuprofile/report.py build/cpuprofile/skaks.sample.txt
python3 -B -m experiments.cpuprofile.trials reference fetch unroll unroll8 unroll16
python3 -B -m experiments.cpuprofile.compare screen1 11 3 fetch unroll
python3 -B -m experiments.cpuprofile.compare screen2 11 3 unroll8 unroll16
python3 -B -m experiments.cpuprofile.compare final 11 2 ../release/src/skaks
```

## Repeatability check

At depth 16, all six positions had identical node counts across three
cold-history iterations. The tactical midgame gave 19,365,678 every
time. Warm mode reproduced the old binary's 18 individual node counts
exactly (90,903,049 total). Cold mode searched 121,128,876 total. Never
compare elapsed times across modes as a speed measurement.
