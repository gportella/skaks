# Eight-thread search and selective extensions

This experiment builds on the [missing-move reduction trial](../tree/STRUCTURE.md).
The baseline has Fast Root switched on. The experimental search removes two
plies inside the tree when a transposition table is active but no usable move
was found. This requires at least four plies remaining, no check, no excluded
move, and a window outside the mate band. All tests leave the playing binary
and its settings untouched.

## Design

The book builder deduplicates positions after 16 plies, removes every opening
exit in the previous 500-position book, then splits the remaining 391 into
96 for eight-thread play, 64 for screening and 231 for confirmation. These
sets are disjoint within this campaign. Some lines appeared in older work.
Each opening is played with colors reversed. The five screens use the same
opening sequence. Every game uses 128 MiB hash per engine, internal books
off, 100 ms fastchess time allowance and a 200-move cap. Logistic SPRTs
test 0 versus +20 Elo at 5% error thresholds with boundaries ±2.94.

| Run | Candidate | Control | Clock | Threads per side | Pairs |
|---|---|---|---|---:|---:|
| Eight-thread | Missing-move reduction | Fast Root | 0.6 + 0.006 | 8 | 96 |
| Screen | One additional change | Missing-move reduction | 0.5 + 0.005 | 1 | 64 |
| Confirmation | Selected variant | Missing-move reduction | 0.75 + 0.01 | 1 | 192 |

One eight-thread game ran at a time alongside four single-thread screening
games. The confirmation permits five concurrent games. CPU load and game
clocks limit interpretation. These are ordinary Release builds.

## Candidate rules

- **budget** allows checking moves to recover lost depth and extend one
  ply beyond the iteration target, or two on a PV or cached move.
- **forcing** keeps check extensions on the PV, cached moves, first moves,
  captures, promotions, evasions, killers and countermoves. Both check
  variants avoid stacking a check extension on a positive TT extension.
- **adaptive** lets eligible late quiet replies reach quiescence if the
  position is not improving, the move has no positive history, and it is
  at least the fourth searched move. PV, cached and mate-window moves
  retain the one-ply floor.
- **trend** adds half a ply of reduction for unproven quiets more than
  160 cp below alpha. It subtracts half for early alternatives near alpha
  at nodes where a cutoff is not expected.
- **protect** limits the missing-move reduction to one ply on the PV and
  at nodes where a cutoff is not expected.

The screening rule selects the highest scoring variant that scores at
least 53%, or at least 50% with a median node reduction of 10% or more.
Lower median work breaks ties. This is exploratory selection. Only the
independent match tests the selected additional rule on held-out positions.

Fixed-depth work uses raw UCI node counts on the 20 previous positions at
depth 12 with a cold hash per search. Reduced and baseline results must
reproduce the previous run's move and node totals. Reports take the median
of per-position ratios. In particular, changing the transition to quiescence
affects node accounting, so changes in node count alone cannot show speed
or playing strength.

## Results

All eight configurations passed 153 tests each. The eight-thread match
scored 56 wins, 87 draws and 49 losses for the missing-move reduction
against Fast Root (51.82%, LLR +0.15). Median first-move depth was 10
for both sides. A separate single-thread depth-12 test found 21.5% fewer
nodes at the median, with a different move on seven of 20 positions.

The following comparisons all use the missing-move reduction as control.
The node column gives the additional change at depth 12.

| Screen | W / D / L | Score | LLR | Median nodes |
|---|---:|---:|---:|---:|
| budget | 40 / 52 / 36 | 51.56% | +0.03 | unchanged |
| forcing | 46 / 51 / 31 | 55.86% | +1.52 | −2.3% |
| adaptive | 34 / 58 / 36 | 49.22% | −0.63 | −16.3% |
| trend | 39 / 53 / 36 | 51.17% | −0.06 | −6.0% |
| protect | 38 / 57 / 33 | 51.95% | +0.13 | −14.5% |

The selected forcing rule finished the held-out match at 107 / 185 / 92
(51.95%, +13.58 ±23.45 Elo, LLR +0.49). No match crossed an SPRT
boundary. Keep these changes experimental. Do not combine the selected
screen with its confirmation or add estimates across different controls.

## Shared raw NNUE cache

A separate experiment against Fast Root adds a 4 MiB process-wide cache
behind the private cache. A single atomic read or write transfers the full
position key, halfmove clock and raw score. This assumes a fixed network.
The cache passed 60 ponder cycles including active reconfiguration and
shutdown. One thread reproduced all 20 scores, PVs and node counts at
depth 12. The eight-thread benchmark alternates engine order across four
passes at depth 14, restarting workers each pass. Each metric takes the
median of paired ratios per position and then the median across positions.

Median wall time fell 1.7% at one thread and 1.5% at eight threads.
Eight-thread NPS rose 1.9%, with shorter wall times on just 11 of 20
positions. This is too small and inconsistent to justify a new shared
data structure. No Elo test was run for this cache.

All 1,216 game records matched the paired openings and match statistics.
One protect game was adjudicated. All other games ended normally.

## Reproduction

Run from the repository root with a matching Ninja Release build in
`build/release`, the prior books listed in book.py, the reference
`build/tree/shape.json`, Python 3.10+ with python-chess, and fastchess.
Use a fresh build/stride directory. Book and match creation intentionally
fail on existing results. The shared trial requires lock-free 16-byte atomics.

```sh
set -eu
unset MACOSX_DEPLOYMENT_TARGET SDKROOT CFLAGS CXXFLAGS LDFLAGS CPPFLAGS
export SKAKS_TEST_SYZYGY="$HOME/.local/share/skaks/Syzygy345WDL:$HOME/.local/share/skaks/Syzygy345DTZ"
python3 -B -m experiments.stride.build base reduced
python3 -B -m experiments.stride.book
sh experiments/stride/play.sh eight reduced base &
eight_pid=$!
python3 -B -m experiments.stride.variants budget forcing adaptive trend protect
python3 -B -m experiments.stride.cost budget forcing adaptive trend protect
for name in budget forcing adaptive trend protect; do
    sh experiments/stride/play.sh screen "$name" reduced
done
wait "$eight_pid"
name=$(python3 -B -m experiments.stride.rank)
if [ -n "$name" ]; then
    sh experiments/stride/play.sh confirm "$name" reduced
fi
python3 -B -m experiments.stride.verify build/stride/*-*-*/
python3 -B -m experiments.stride.shared
build/stride/shared-tests
python3 -B experiments/parallel/ponder_stress.py build/stride/shared
python3 -B experiments/depth/cache_workers.py --shared
```
