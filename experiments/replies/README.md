# Quiet replies and eight-thread verification

The three variants are isolated changes from the same Release control.
Every engine uses Fast Root, 128 MiB of hash and no internal opening book.
The eight-thread test uses the same [light patch](../ordercost/light.patch)
and the same two binary SHA-256 values as the earlier one-thread runs.
Its 96 opening pairs do not overlap either earlier match for this patch.

* **light** gives 32 ordering points for a quiet escape from a cheaper
  piece that just moved.
* **rich** indexes continuation history by the type of the replying
  piece as well as its destination. The parent piece already identifies
  the side. The table grows from 208 KiB to 1,248 KiB per instance and
  uses heap storage. An extra regression test checks ordinary learning,
  cutoff updates and clearing for two replies to f3.
* **guard** gives half a ply back before rounding the late move reduction
  for the same escapes. There is no ordering bonus in this build.

The patch builders recompile isolated objects using the Release Ninja
commands. The rich build also recompiles every consumer of the changed
header listed in Ninja's dependency database. Both patches passed the
153 existing tests and rich passed its added test.

## Fixed depth

Across 100 positions from the same Sable match at depth 12, one thread,
cold hash per position. The control is the saved reference. Rebuilding
light reproduced the prior moves and raw node counts on all 100 positions.

| Change | Median node change | Positions with fewer nodes | Changed move | First-move cutoff rate |
|---|---:|---:|---:|---:|
| Control | — | — | — | 82.72% |
| light | −2.09% | 54 | 20 | 82.65% |
| rich | +5.81% | 46 | 24 | 83.04% |
| guard | 0.00% | 49 | 17 | 83.18% |

These ratios measure work at fixed depth. They do not measure throughput
or strength. The control and light comparisons include the initial 20
positions from the design stage.

## Games

Self-play uses fastchess logistic SPRT at 0 and +20 Elo, alpha and beta
0.05, boundaries ±2.94. The eight-thread match uses 0.6 + 0.006 and a
single concurrent game. The two one-thread screens use 0.5 + 0.005 with
two concurrent games and the same 64 reversed opening pairs. A 100 ms
time allowance and a 200-move cap apply. Builds, the fixed-depth check
and screens overlapped parts of the eight-thread match. Interpret results
as short-clock tests on a shared machine.

| Candidate | Threads | Games | W / D / L | Score | LLR |
|---|---:|---:|---|---:|---:|
| light | 8 | 192 | 57 / 89 / 46 | 52.86% | +0.69 |
| rich | 1 | 128 | 35 / 60 / 33 | 50.78% | −0.16 |
| guard | 1 | 128 | 34 / 54 / 40 | 47.66% | −0.87 |

The light trial gave +19.93 ±33.43 Elo. The median first turn after the
book reached depth 10 and selective depth 20 for both engines. The two
engines picked the same move on 71 of 96 openings. One guard game reached
adjudication and all other self-play games ended normally. No test passed
an SPRT boundary. The two new screens did not justify adding either change
to light.

## External comparisons

Two fixed 64-game matches per opponent used the same 32 color-reversed
opening pairs for the control and light. The matches ran side by side,
four concurrent games each at 1 + 0.02, one thread per engine. Sable
retained its default 100 ms Move Overhead. Onyx had OwnBook off.
The book was the earlier 500-position book excluded from all three
self-play sets. Paired standard errors use the 32 differences in mean
points per opening. This estimates uncertainty across these sampled
openings, with no adjustment for multiple comparisons or shared load.

| Opponent | Control W/D/L | Control score | Light W/D/L | Light score | Change ± one paired SE |
|---|---|---:|---|---:|---:|
| Sable 3.0.0 | 43/15/6 | 78.91% | 44/17/3 | 82.03% | +3.13 ±4.73 pp |
| Onyx 2.0 | 26/20/18 | 56.25% | 33/22/9 | 68.75% | +12.50 ±7.01 pp |

Six Onyx games reached adjudication. There were no time losses or unpaired
games. The differences are too uncertain to justify changing the default.
These very short clocks, especially relative to Sable's overhead, limit
comparison with longer games.

## Reproduce

Use the same Release archive and executable, the earlier ordercost JSON
files, stride books and the drive book. Use new match directories. The
external scripts expect the local Ponder engine paths on macOS.

```sh
python3 -B -m experiments.ordercost.escape
sh experiments/ordercost/play.sh eight light base
python3 -B -m experiments.replies.build rich guard
sh experiments/replies/play.sh screen rich base
sh experiments/replies/play.sh screen guard base
python3 -B -m experiments.replies.work rich guard light
python3 -B -m experiments.stride.verify build/ordercost/eight-light-base build/replies/screen-*/
sh experiments/replies/gauntlet.sh
python3 -B experiments/depth/verify_match.py build/replies/sable-* build/replies/onyx-*
python3 -B -m experiments.replies.compare light
```
