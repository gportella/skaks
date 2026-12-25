# Where the search grows

Skaks 0.22.0 and local Sable 3.0.0 searched 100 distinct FENs from 100
earlier timed games between the engines. We cycled through plies 20, 36,
52, 68 and 88, stepping back for short games, duplicates and positions
with fewer than eight pieces or three legal moves. Each engine used one
thread and 32 MiB hash. Each FEN started with ucinewgame. We alternated
which engine went first. This is a sample from one matchup.

| Depth | Skaks median nodes | Sable median nodes | Selective root scouts |
|---:|---:|---:|---:|
| 3 | 3,108 | 467 | 1,667 |
| 5 | 10,431 | 1,855 | 4,991 |
| 8 | 48,595 | 6,754 | 27,879 |

The biggest gap opens early. The median geometric growth per ply from
depth 5 to 8 was 1.64 for Skaks, 1.57 for Sable and 1.73 for selective
root scouts. The scouts lower the initial cost, with less benefit as the
search gets deeper. Nominal depth and node accounting differ by engine.
Skaks counts both the depth-zero negamax entry and the handoff to
quiescence. Sable enters quiescence directly.

| Through depth 8, aggregated | Skaks | Sable |
|---|---:|---:|
| First searched move / move cutoffs | 85.85% | 86.00% |
| Quiescence / reported nodes | 40.54% | 66.67% |
| LMR verification / reduced probes | 0.55% | 1.26% |
| TT hits / probes | 39.04% | 47.41% |
| TT cutoffs / probes | 11.03% | 25.04% |
| Evaluator requests | 3,046,216 | 395,451 |
| Network evaluations after Skaks score cache | 2,364,781 | 395,451 |
| Approximate network evaluations per second of search | 946k | 1,318k |

The instrumented builds reproduced all 100 depth-eight node counts and
best moves. Rates divide counted calls by summed engine-reported times
of uninstrumented runs. Sable's median time of 2 ms has substantial clock
quantization. These rates include the rest of search. The Sable counter
measures entry to its active evaluator. Both engines have different
networks. TT policy, repeated probes and the mix of visited positions
affect cutoff rates. A higher hit rate alone is not a strength target.

## Experiments

For single-PV unrestricted roots, try a null window on quiet challengers
after the first three moves from depth two. Keep checks, responses to
check, promotions, captures, king moves, killers, countermoves, TT moves,
mate windows and aspiration retries on the existing path. Verify every
alpha raise with the original full window. In the 100-position sample,
27 depth-eight best moves changed. The other experiment reduced late
low-history quiet replies at depth two straight to quiescence.

The screen used 60 identical opening pairs per variant, one thread, 32 MiB,
12,000 nodes per move. The selected root variant alone went to the
separate confirmation book for a logistic SPRT at 0 and +20 Elo, alpha and
beta 0.05, 300-pair limit.

| Test vs control | W / D / L | Score |
|---|---:|---:|
| Late quiet root scouts | 46 / 48 / 26 | 58.33% |
| Shallow reduction | 31 / 44 / 45 | 44.17% |
| Both | 43 / 46 / 31 | 55.00% |
| Root scouts, independent confirmation | 95 / 84 / 57 | 58.05% |

Confirmation accepted H1 with LLR 2.97 versus 2.94. The estimate
of +56.43 ± 34.38 Elo is specific to this fixed-node self-play test.

## Time

The original 200 ms movetime request returned after median wall times
of 180 ms for Skaks and 96 ms for Sable. To remove the engines' time
reserves we also sent go infinite and issued stop after 150 ms. The
table includes completed iterations reporting at most 150 ms. Stop
delivery and output latency can extend actual wall time.

| Engine | Median depth | Median seldepth | Median reported NPS |
|---|---:|---:|---:|
| Skaks control | 11 | 22 | 1,910,914 |
| Skaks root scouts | 12 | 22 | 1,805,633 |
| Sable 3.0.0 | 17 | 27 | 2,025,158 |

## Reproduce

Run from the repository root with a release Ninja build, python-chess,
Fastchess, the existing Sable checkout and its cached Cargo toolchain
under build/sable-comparison. Keep the original Ponder 0.22.0 binary
in build/ponder/releases/0.23.0/skaks-0.22.0-backup. The game archive is
build/drive/combined-sable/games.pgn. Use fresh match output directories.

```sh
for variant in control quiet shallow both; do
  python3 experiments/cuts/build.py "$variant"
done
python3 experiments/cuts/sable_stats.py
python3 experiments/cuts/nnue.py
python3 experiments/cuts/bench.py time release sable
python3 experiments/cuts/bench.py depth release sable quiet shallow both
python3 experiments/cuts/bench.py stats release metered count quiet shallow both
python3 experiments/cuts/bench.py equal release sable quiet
python3 experiments/cuts/report.py release sable quiet shallow both
for variant in quiet shallow both; do
  sh experiments/cuts/play.sh "$variant" control screen
done
sh experiments/cuts/play.sh quiet control confirm
python3 experiments/cuts/clock_book.py
sh experiments/cuts/clock.sh
sh experiments/cuts/clock.sh 12000
sh experiments/cuts/clock.sh 60000
python3 -m experiments.cuts.games
python3 experiments/budget/report.py cuts/replay-12000 cuts/replay-60000 cuts/clock
python3 experiments/cuts/verify.py
```

## Cache handoff

Negamax already probes the transposition table before entering quiescence.
Previously it forwarded a miss but repeated a hit. The updated path hands
over the probe result only at the initial quiescence position. The
quiescence policy still decides whether the cached score is usable.
This removed 60,591 of 3,783,373 probes (1.60%) while preserving 417,260
TT cutoffs, 3,046,216 evaluation requests and 2,054,945 quiescence nodes.
These checks used one thread. In parallel search a concurrent write can
change what a second probe would have observed.

For a paired timing test, place builds from immediately before and after
that handoff change in build/cuts/preprobe and build/cuts/reuse and run
`python3 experiments/cuts/probe.py`. Each position runs four times per
binary, alternating first engine. Compare median wall times within each
position and bootstrap the median percentage saving across positions.

## Does the root gain transfer to game clocks?

We reserved 100 opening pairs outside the screen and confirmation sets.
Each pair played once per budget with colors reversed. Intervals use
10,000 bootstrap resamples of entire pairs. Depth is the median of the
first ten moves per side after book.

| Budget | Scout W / D / L | Score (95% interval) | Control → scout depth |
|---|---:|---:|---:|
| 12,000 nodes | 79 / 81 / 40 | 59.75% (54.8–64.8%) | 4 → 6 |
| 60,000 nodes | 52 / 100 / 48 | 51.00% (46.2–55.8%) | 8 → 9 |
| 1 second + 10 ms | 47 / 90 / 63 | 46.00% (40.8–51.2%) | 9 → 10 |

Raising the fixed budget from 12k to 60k cost 8.75 percentage points
(paired interval −15.2 to −2.2). The further change to the clock was
−5.0 points (−11.8 to +2.0). Both sides used a median 48 ms on their
first ten moves in the clock match, with median nodes 78,337 for the
control and 71,555 for scouts. Keep scouts off by default. To reproduce
the trial with the integrated build, set SKAKS_QUIET_SCOUT=1.
The extra depth did not establish a timed strength gain.

Across the 800 timing searches the median wall-time saving from reusing
the probe was −0.18% (95% paired interval −0.59% to +0.40%). The lookup
count dropped but there was no measurable speed gain.
