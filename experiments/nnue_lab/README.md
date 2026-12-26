# NNUE and search trials on Skaks 0.23.1

The release on main has Fast Root available and keeps the original quiet
ordering. The [Light trial](../ordercost/README.md) was run separately with
Fast Root enabled on both sides. At 5 + 0.1, one search thread per engine,
128 MiB hash, six concurrent games within a single match and 32 reversed
opening pairs, Light scored 13 wins, 37 draws and 14 losses (49.22%,
LLR −0.45). Two games reached adjudication. There were no time losses.
No other matches or builds ran during that test. All games finished before
compilation of these new experiments began.

## Network work

We counted cache probes and actual calls into both networks separately
from timing. The 20 positions are in [positions.fen](../depth/positions.fen).
Each new position begins with ucinewgame. The worker's original private
score cache remains available across searches. The release control and
the isolated build with switches off agreed on final PV, score, nodes
and move for each single-thread search.

Each search TT in the cache trial owns a separate array for static NNUE
scores. It adds 8 MiB to a 128 MiB TT and retains the original four-entry
cluster layout. Each lock-free 16-byte slot stores the full Stockfish key,
exact halfmove clock and White-relative centipawns before Skaks corrections.
The score includes Stockfish's own rule-50 adjustment. The table clears
with the TT. This is extra memory, so it only tests the potential from
shared score reuse. Repacking the main search entries would require a
separate test of its replacement and collision behavior.

| One thread to depth 11 | Probes | Private hits | Shared hits | Large net calls | Small net calls | Both nets |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 1,692,416 | 186,316 | 0 | 1,141,851 | 374,644 | 10,395 |
| Shared scores | 1,692,416 | 186,316 | 92,937 | 1,072,749 | 350,507 | 10,093 |
| Small net above 450 | 2,147,292 | 219,734 | 0 | 1,219,150 | 777,707 | 69,299 |
| Small net only | 3,266,923 | 267,679 | 0 | 0 | 2,999,244 | 0 |

The existing large and small networks are used unchanged. The stock
material threshold is 962 in Stockfish units. Lowering it to 450 keeps
the fallback to the large net on close evaluations. Small-only disables
that fallback. It increased the total number of evaluations substantially.

The adapter made 1,991,100 non-null pushes at one thread. In 307,387
(15.44%) there was no subsequent network evaluation anywhere in the
subtree. At eight threads and depth 13 the corresponding baseline was
3,702,747 of 20,346,911 (18.20%). These pushes record position changes
and accumulator differences. The actual feature transforms are lazy.
The counts include positions where the checkers or other incremental
state were still needed, so they do not represent wasted CPU percentages.

## Fixed depth

Four uninstrumented timing passes rotated the launch order by position
and pass. Each metric takes the median of paired ratios for each position
then the median across positions. A positive time change means slower.

| Variant | Threads | Depth | NPS change | Nodes change | Wall time change |
|---|---:|---:|---:|---:|---:|
| Shared scores | 1 | 11 | +1.16% | 0% | −1.15% |
| Shared scores | 8 | 13 | +4.01% | +3.98% | −0.69% |
| Small net above 450 | 1 | 11 | +8.51% | +8.60% | +3.17% |
| Small net only | 1 | 11 | +91.70% | +43.19% | −17.87% |

The shared cache reproduced every single-thread search. Both changes
to network selection switched 8 of 20 moves. At eight threads, scheduling
changes the tree and timing. The extra cache recovered 1,491,254 of
13,653,972 probes during the instrumented run, but gained little on time
in the four timing passes. Keep it experimental.

## Search changes

* **keys** reads the existing incremental pawn and color-specific non-pawn
  Zobrist keys from the synchronized Stockfish position. It averages white
  and black non-pawn corrections to preserve the overall weight. It adds
  one 16K array per side per worker. The original board-derived keys remain
  a fallback when an adapter cannot supply the incremental keys.
* **gravity** applies bounded forgetting proportional to the magnitude of
  each update, with the original keys, scale and update limit.
* **probcut** uses noisy generation and SEE, tests quiescence first, then
  uses a one-centipawn verification window. It skips sufficiently deep
  contradictory TT upper bounds and stores a successful lower bound at
  the reduced depth. This tests the redesign together.
* **verify** restores one fewer ply on marginal fail highs by quiet moves
  at expected cut nodes with no positive main or continuation history.
  It preserves full verification for PV searches and mate windows.

At depth 11, keys added 10.16% median nodes, gravity cut 0.98% and ProbCut
cut 3.47% in a single pass on 20 positions. They changed 10, 4 and 7 best
moves respectively. The verification trial had a median ratio of 1.00
across the 100-position depth-12 reference and changed 20 best moves.
All three search switches passed 154 tests separately, as did the cache
and the verification trial.

## Game screens

Every trial plays only its own control. The common 64 openings are reversed
by color. Fast Root is on for both sides, with one thread each, 128 MiB
hash, 0.5 + 0.005, 100 ms fastchess time allowance and a 200-move cap.
The logistic SPRTs test 0 versus +20 Elo, alpha and beta 0.05, with
boundaries ±2.94. Matches ran sequentially. Six games ran concurrently
per match until time forfeits prompted reducing concurrency to four in
the small-only and LMR verification trials.

| Change | Games | Wins / draws / losses | Score | LLR |
|---|---:|---|---:|---:|
| Split correction keys | 128 | 34 / 53 / 41 | 47.27% | −0.94 |
| ProbCut | 128 | 32 / 59 / 37 | 48.05% | −1.01 |
| Gravity | 128 | 49 / 28 / 51 | 49.22% | −0.47 |
| Small net above 450 | 128 | 45 / 34 / 49 | 48.44% | −0.48 |
| Small net only | 100 | 7 / 7 / 86 | 10.50% | −2.96 |
| Adaptive LMR verification | 128 | 43 / 39 / 46 | 48.83% | −0.66 |

The key trial's final LLR was read from fastchess before a shell script
edit overwrote its text log. The complete PGN and JSON checkpoint remain.
All scores, paired outcome counts and opening exits were checked against
PGN and JSON. Gravity had one time loss per side. The earlier switch to
the small network had six candidate time losses and two control time
losses. Dropping whole pairs containing a timeout gave 49.19% for gravity
and 49.58% for the earlier switch. These are sensitivity checks only.
The small-only trial had no time losses. It crossed the lower boundary.
The built-in small net is a poor replacement for the big one in balanced
positions at this clock. This test says little about an independently
trained intermediate-sized network.

## Previous tests to consider before repeating the other proposals

* [Replacing IID](../iir/README.md) and [missing-move reductions](../tree/STRUCTURE.md)
  have both been tested. The latter gained depth, then scored 52.05% on
  512 additional games with LLR +0.70.
* [Skipping internal PVS retries above beta](../tree/README.md) scored
  47.66% over 256 games. [Signed cutoff updates](../learning/README.md)
  scored 49.58%. These are different controls and clocks.
* [Capture history and LMR tuning](../signals/README.md) already have
  separate screens. The joint four-parameter LMR candidate scored 50.54%
  over 560 held-out games and crossed the lower boundary against +20 Elo.
* [Helper voting and scaling](../profile/README.md) have a prototype.
  The voting study changed only three choices in a 40-position sample.

## Reproduction

Run from the root with a matching Apple silicon Ninja Release build,
the local stride and drive books, prior ordercost JSON files, python-chess
and fastchess. The release executable is the control for Light and verify.
The archived Light candidate can be rebuilt with the ordercost generator.
The NNUE and search lab variants each have their own matched lab control.
Use fresh match directories. Run each match separately.

```sh
set -eu
python3 -B -m experiments.ordercost.escape
mkdir -p build/replies
cp build/ordercost/light build/replies/light
sh experiments/replies/play.sh long light base
python3 -B experiments/depth/verify_match.py build/replies/long-light-base
python3 -B -m experiments.nnue_lab.build
LAB_SHARED=1 build/nnue_lab/lab-tests
python3 -B -m experiments.nnue_lab.measure counts 1 11 1 base tt early tiny release
python3 -B -m experiments.nnue_lab.measure counts 8 13 1 base tt
python3 -B -m experiments.nnue_lab.measure lab 1 11 4 base tt early tiny
python3 -B -m experiments.nnue_lab.measure lab 8 13 4 base tt
python3 -B -m experiments.nnue_lab.build search
for flag in LAB_KEYS LAB_GRAVITY LAB_PROBCUT; do
    env "$flag=1" build/nnue_lab/search/lab-tests
done
python3 -B -m experiments.nnue_lab.measure search 1 11 1 base keys probcut gravity release
python3 -B -m experiments.nnue_lab.lmr
build/nnue_lab/verify-tests
python3 -B -m experiments.nnue_lab.check_lmr
for name in keys probcut gravity early tiny verify; do
    sh experiments/nnue_lab/play.sh "$name"
done
python3 -B -m experiments.nnue_lab.verify build/nnue_lab/screen-*-base
```
