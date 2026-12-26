# How Skaks spends search depth

The same 20 cold positions and single-thread 128 MiB configuration as
the [tree audit](README.md) were used with Fast Root enabled. Both
instrumented engines reproduced their unmodified moves and raw node
counts on all 20 positions at depth 12. The counts below include each
completed iterative deepening search through depth 12.

| Measurement | Skaks | Sable 3.0.0 |
|---|---:|---:|
| Positive-depth negamax calls | 1,334,683 | 359,812 |
| Entry window wider than one centipawn | 12.22% | 3.28% |
| Same measure excluding the mate position 14 | 6.44% | 3.19% |
| Depth-zero calls at or beyond the current iteration's target ply | 41.13% | 22.23% |
| Internal iterative reduction events | 1,064 | 34,058 |
| Plies removed by internal iterative reduction | 1,064 | 68,116 |
| Mean reduction on an LMR probe | 2.67 | 3.11 |
| Net positive extension plies on searched moves | 53,894 | 919 |

A wide entry window does not imply a PV designation. Skaks marked 24,252
positive-depth calls as PV, 980,898 as expected cuts, and 329,533 as
other non-PV. Of 163,125 wide calls, 138,873 were non-PV, including 82,704
in one mating position. Sable searches root moves outside negamax and
classifies nodes by window. The horizon histogram counts depth-zero calls
before tactical continuations. It does not describe the deepest line or
the proportion of legal branches searched.

Skaks gave 55,490 check extensions before TT extension adjustments. Sable
uses singular extensions without the blanket check extension. Skaks also
ran 655 preliminary searches without a cached move, accounting for 134,159
adjusted nodes across 3,686,601. Sable instead reduces eligible nodes by
two plies when a hash move is missing. These counters reflect different
trees, so they cannot by themselves identify causal gains.

## What the interventions change

All variants are isolated from the installed engine. Each uses the
corresponding executable with its switch off as the opponent. Fixed-depth
effects are medians of paired node changes. The first four use adjusted
node counts. The last two use raw counts because changing when the search
enters quiescence changes the number of double-counted transitions.

| Switch | Rule | Node change | Changed move / 20 |
|---|---|---:|---:|
| WINDOW | Scout interior alternatives when alpha is outside the mate band, including wide non-PV windows | −0.5% | 4 |
| NO_CHECK | Suppress automatic check extensions while retaining singular extensions | −19.7% | 6 |
| REDUCE | Reduce two plies at depth 4+ with an active TT but no cached move, below the root, outside check, exclusions and mate windows | −21.9% | 7 |
| COMBINED | Apply NO_CHECK and REDUCE together | −34.9% | 8 |
| HORIZON | Let an eligible non-PV quiet reduction reach quiescence directly, starting at parent depth three | −11.6% | 5 |
| SHALLOW | Allow the same reduction from parent depth two as well | −8.5% | 10 |

An initial REDUCE prototype also fired with the TT completely disabled.
It failed the correction-history warm-search test. The tested version
requires an active TT. All six final configurations passed 153 tests each.
The WINDOW variant reduced the wide-call share from 6.44% to 3.02% outside
position 14, with little effect on median work.

## Incremental evaluation

An independent adapter build counted calls over complete move subtrees.
Among 3,585,836 matched real pushes and pops, 488,611 had no network
forward pass, 318,540 had no incremental evaluation request, and 193,391
had neither an evaluation request nor a check query before undo. These
are nested sets. A descendant query counts against all its ancestors.
The adapter served 3,089,185 requests with 2,805,427 forward passes.
Only 5.4% of pushes were unused by both query types, which limits the
case for simply deferring updates. These counts do not measure the cost
of implementing incremental features directly on the Skaks board.

## Game tests

Fastchess used 0.5 + 0.005, one thread and 128 MiB hash per side with
Fast Root enabled. Each screen used the same 64 reversed opening pairs,
so comparisons are against each variant's own control. The hypothesis
pair was 0 versus +20 logistic Elo at 5% error thresholds. We extended
REDUCE and HORIZON after seeing favorable scores. Extended totals include
the original games. Testing multiple variants increases selection risk.

Each side in a screen used the same executable with a different environment
setting. The first four switches used the instrumented search, so the cost
of counters can affect their timing. HORIZON and SHALLOW used a separate
build with the normal search. In both sets the control was Fast Root.

I edited the launcher while two jobs were running. A trailing command
overwrote the REDUCE text log after 128 games and interrupted the COMBINED
footer. The REDUCE checkpoint and PGN matched on individual totals and
the pair distribution. The COMBINED checkpoint stopped at 120 games, so
the verifier compared all 128 PGN results to the individual game log,
final W/D/L summary and pair counts. Both original runs were complete.
The REDUCE extension resumed from its verified 128-game checkpoint.

For confirmation, both Release builds omit the extra counters and
experimental switches. Only the missing-move search rule changes.
Moves and node counts match their respective measured versions on all
20 positions. Both passed 153 tests. The confirmation book excludes
all 148 opening exits from the extended REDUCE screen and deduplicates
the remaining positions by EPD. It contains 352 positions. The independent
test uses 0.75 + 0.01, six concurrent games, one thread per engine,
128 MiB hash and the same hypotheses with a 256-pair cap.

## Reproduction

Use the [tree audit prerequisites](README.md#reproduction), including its
cold reference JSON. Use a fresh output directory for each match. Run
from the repository root with a Python environment containing python-chess.

```sh
python3 -B experiments/cuts/sable_stats.py --tree
sh experiments/tree/build_shape.sh
python3 -B -m experiments.tree.shape
python3 -B -m experiments.tree.adapter
python3 -B -m experiments.tree.floor
for flag in TREE_BASE TREE_HORIZON TREE_SHALLOW; do
  env "$flag=1" build/tree/floor-tests
done
python3 -B -m experiments.tree.floor_cost
for flag in NO_CHECK REDUCE WINDOW COMBINED HORIZON SHALLOW; do
  sh experiments/tree/play_shape.sh "$flag"
done
sh experiments/tree/extend_shape.sh REDUCE
sh experiments/tree/extend_shape.sh HORIZON
sh experiments/tree/confirm.sh
python3 -B experiments/tree/check_shape.py build/tree/shape-*/ build/tree/extended-*/ build/tree/confirmation/
python3 -B -m experiments.tree.parallel_depth
```

## Match results

| Trial | Games | Wins / draws / losses | Score | LLR |
|---|---:|---|---:|---:|
| WINDOW | 128 | 37 / 56 / 35 | 50.78% | −0.21 |
| NO_CHECK | 128 | 34 / 55 / 39 | 48.05% | −1.07 |
| REDUCE screen and extension | 296 | 102 / 128 / 66 | 56.08% | +2.97 |
| COMBINED | 128 | 40 / 54 / 34 | 52.34% | +0.24 |
| HORIZON screen and extension | 512 | 163 / 199 / 150 | 51.27% | −0.18 |
| SHALLOW | 128 | 42 / 44 / 42 | 50.00% | −0.30 |
| REDUCE independent confirmation | 512 | 151 / 231 / 130 | 52.05% | +0.70 |

All 1,832 games were paired. Four games reached adjudication and none
ended on time. The exploratory REDUCE match crossed +2.94 but the
confirmation reached its cap inside the boundaries. Its estimated Elo
difference was +14.26 ± 21.73. The two samples used different clocks and
instrumentation. Do not pool the LLRs. The actual opening positions were
disjoint, as verified by `python3 -B -m experiments.tree.check_openings`.

## Eight threads

After all games finished, the two uninstrumented builds alternated search
order across 20 positions. Each search used a cold 128 MiB hash, eight
threads, Fast Root and a one-second movetime. Median engine time was
950 ms for both. The [candidate patch](reduced.patch) raised median depth
from 16.5 to 18 and median selective depth from 29 to 30. It went deeper
on 14 positions, tied on three and went less deep on three. Twelve searches
reached depth 18 compared with six for the control. The builds agreed on
13 of 20 moves. This single pass is sensitive to scheduling. Reducing
branches also changes the meaning of reported depth.

The evidence supports further testing of the existing core. Preserve the
current default until there is stronger evidence from play at the intended
thread count. No production search changes were applied in this audit.
