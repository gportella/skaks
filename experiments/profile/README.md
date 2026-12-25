# Throughput and search experiments

Run from the repository root with the release Ninja build, its fetched dependencies, Apple Clang and Python with python-chess. The local 100-position test set uses the same game PGN as the cuts experiments. Keep compilation and other CPU-intensive activity separate from clock tests. Each match needs a fresh output directory.

## Profile-guided optimization

```sh
sh experiments/profile/build.sh
python3 -B -m experiments.profile.run release/src/skaks profile/use/src/skaks
```

The build trains on every third position in the 130-position parallel replay set at depth 9. The test interleaves release and PGO on 100 game positions at the same depth and checks each best move and final node count. Both builds use release optimization, ThinLTO and NEON. The training and optimized binaries live under build/profile. Clang discarded one zero-count profile mismatch in yaml-cpp during linking.

The first run took 4.604 s for release and 4.391 s for PGO, or 1.792 and 1.879 million nodes/s. The median paired speed ratio was 1.048. All 100 moves and node counts matched. This measures single-thread speed. A speed ratio does not imply the same change in game score.

## Root workers

```sh
python3 -B experiments/learning/build.py --split
python3 -B experiments/learning/build.py --root
SKAKS_TEST_SYZYGY="$PWD/build/kqtest" SKAKS_UCI_LOG=/dev/null build/learning/root-tests
python3 -B experiments/parallel/ponder_stress.py build/learning/root
python3 -B -m experiments.profile.scale
sh experiments/profile/play.sh
sh experiments/profile/play.sh root-confirm
```

The original root.patch prototype replaces tree splitting with a single broadcast per root. Each persistent helper takes a local board and history from a snapshot, uses its own NNUE and correction tables, skips staggered iterations and shares the TT. The coordinator decides the move and clock. Node-limited searches remain serial. Helpers publish node counts at completed iterations and exit, so live counts can lag. Final counts include all helper work, including duplicate searches. Depth and selective depth refer to the coordinator. The prototype passed 148 tests and 60 ponder cycles including stop, ponderhit, resize, new game and shutdown.

The scale test alternates order over 12 positions with 128 MiB hash per engine, 500 ms requested per position and the engine's time reserve. It divides final node totals by measured wall time. The first run encountered a large change in background load, dropping to 0.27 million nodes/s on one thread. Avoid using it as a scaling estimate.

## Tree size

```sh
python3 -B experiments/learning/build.py --prune
python3 -B -m experiments.profile.prune
```

Compare against the saved depth-9 searches. The RFP trial changes only the margin for depths 3–8 from 400 to 300. The late move pruning trial extends child depths 4 and 5 with limits of 15 and 23. The quiet futility trial adds margins of 550 and 700 for those child depths. The window trial sets the initial aspiration window to 50 via UCI. The last run combines all four. Changed best moves need game testing.

## Repeat with the same positions and limits

| Threads | Split MN/s | Root MN/s | Split depth | Root depth |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.496 | 1.476 | 12.0 | 12.0 |
| 4 | 3.412 | 6.225 | 14.0 | 14.0 |
| 8 | 4.813 | 11.0 | 15.0 | 14.0 |
| 12 | 5.238 | 12.672 | 14.0 | 14.0 |

At eight threads the independent workers searched 2.29 times as many nodes but completed one fewer ply. The extra work can overlap between workers. The timing run does not measure game strength.

| Change | Total nodes at depth 9 | Best moves changed out of 100 |
| --- | ---: | ---: |
| Control | 8,250,422 | 0 |
| Lower RFP | 7,863,875 | 17 |
| Deeper late move pruning | 7,942,886 | 10 |
| Deeper quiet futility | 8,177,993 | 2 |
| Narrower window | 8,176,973 | 22 |
| All four | 8,036,192 | 19 |

All 148 C++ tests passed with the three pruning switches enabled. The pruning settings remain experimental.

## Independent roots in clock games

Fastchess ran one game at a time with eight threads and 128 MiB hash per side, 0.5 seconds plus 5 ms, a 100 ms timeout allowance, 16 book plies and a 200-move cap. Each opening was played in both colors. The logistic SPRTs compare 0 with +20 Elo at 5% error probabilities. Both runs use the same frozen binaries. The experiment builder reconstructs the original search file from commit 3b1b8fd plus baseline.patch and links it against the release core. The reconstructed split and root search sources matched the sources used in the games byte for byte.

| Book | W / D / L | Score | LLR | Decision |
| --- | --- | ---: | ---: | --- |
| Drive, seed 823175 | 49 / 44 / 13 | 66.98% | +2.96 | H1 |
| Budget confirmation, seed 823176 | 58 / 48 / 10 | 70.69% | +2.96 | H1 |

The PGNs contained 111 complete color-reversed pairs, with no opening repeated between tests. One game reached adjudication. There were no time losses. The scores are specific to this opponent, machine and time control. The local release incorporates the independent-root design with two changes made after the matches. Worker dispatch follows coordinator-only root checks, and only the coordinator resets and emits aggregate search diagnostics.

For the longer-clock integration check, use a frozen copy of the previous release as build/profile/split-reference. On a new checkout the reconstructed build/learning/split is the corresponding reference. Generate fresh openings from the confirmation book after both matches.

```sh
python3 -B -m experiments.profile.verify
python3 -B experiments/profile/fresh.py
sh experiments/profile/play.sh integrated
```

The integrated release scored 13 wins, 15 draws and 4 losses (64.06%) against the frozen split binary at 1 second plus 10 ms. The 16 fresh pairs reached the cap at LLR +0.89, so this check is inconclusive. The release passed 150 tests, ten consecutive runs of the worker tests, 60 ponder cycles and 64 alternating clock and node searches. All 100 single-thread depth-9 moves and node totals matched the original release.

## Where helpers overlap

```sh
python3 -B experiments/learning/build.py --vote
python3 -B -m experiments.profile.overlap
```

This separate diagnostic build samples negamax positions whose low eight key bits are zero. For each of 40 positions at 250 ms and eight threads, it counts each (position key, remaining depth) once per worker. Of 242,099 such observations, 177,121 were distinct across workers. The other 26.8% were repeats across workers. At least one helper visited 40.8% of the coordinator's sampled set. This excludes quiescence. It measures overlap, including useful TT hits, and cannot quantify wasted time.

All eight workers picked the same move in 32 of 40 positions. A helper reached a greater depth than the coordinator in 11. The voting prototype changed three choices. The games above use only the coordinator's move. The diagnostic build passed 148 tests and 60 ponder cycles.

## 0.23.0 release gauntlet

The release uses independent roots with the coordinator choosing the move. The voting and pruning experiments are disabled. The Ponder build uses Apple Clang, NEON, ThinLTO and profile-guided optimization. The profile filename includes a content hash so Ninja recompiles every affected object after a new training run.

The paired single-thread benchmark ran each of 100 positions twice per build in opposite orders. At depth 9 the ordinary build took 8.875 seconds in total and the profiled build took 8.431 seconds. The median paired speed ratio was 1.054. All best moves and node totals agreed. At eight threads and 128 MiB hash, a separate 24-position test at 250 ms per move gave medians of 12.69 and 12.84 million nodes/s and depth 13 for both builds. The small multithread difference could be noise.

The gauntlet compares the frozen profile-guided binary with three opponents. Each match uses the same randomized opening sequence and plays both colors per opening. Fastchess runs one game at a time at 0.5 seconds plus 5 ms, eight threads, 128 MiB per engine, 100 ms timeout allowance, no Skaks book and a 200-move cap. Sable uses 5 ms move overhead in place of its 100 ms default for this short clock. The logistic SPRT tests 0 versus +20 Elo, with 5% error probabilities and a 64-pair cap. Scores refer to Skaks 0.23.0. The comparison includes all changes between binaries and cannot isolate a single change.

To repeat, use a fresh output directory with the local engine archives and opening book named in gauntlet.sh. The 0.22.0 backup should be the previous Ponder binary. The old reference is 0.20.12-clock+pinsee.retry.tt-pv.sf18.ponder. Sable is the stable 3.0.0 build from the [Sable comparison](../sable/README.md). Historical binaries and PGNs are local artifacts.

```sh
sh experiments/profile/build.sh
python3 -B -m experiments.profile.release_bench
mkdir -p build/ponder/releases/0.23.0
cp build/profile/use/src/skaks build/ponder/releases/0.23.0/skaks
sh experiments/profile/gauntlet.sh
sh experiments/profile/sable_single.sh
python3 -B -m experiments.profile.check_gauntlet
python3 -B experiments/profile/telemetry.py
```

The eight-thread Sable match needs special care. Sable reported zero depth and zero nodes on 1,092 of 3,161 recorded post-book moves in 105 of 106 games. Those replies took a median 25 ms against a 5 ms increment. All games ended normally, but this clock exposed a severe problem for Sable. The data cannot establish how the engines compare in general. The single-thread follow-up uses 1 second plus 10 ms and 32 MiB hash per side with four simultaneous games. It changes both clock and thread count, so it cannot identify which caused the behavior.

The [paired results](pairs.csv) list the opening moves and Skaks points and termination as White and Black. Each comparison used candidate SHA-256 `7cb8b451d6ce54d260ce5151389e89a9a6ae0505f37f8d8263d02e316e12a673`. The match directories store individual PGNs, configuration files and checksums locally.
