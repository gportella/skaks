# What does a missed first move cost?

Run with a current Ninja Release build, python-chess, the previous tree shape
measurements and stride books. The standalone probe instruments the search
loop only. Each cutoff gets the work spent on earlier siblings, excluding
work already assigned to nested cutoffs. This measures exposure to ordering
changes. It cannot predict savings because reordering changes reductions,
bounds, TT contents and the subsequent search.

At depth 12 on 20 positions from Sable games, the Fast Root probe matched
all reference moves and node totals. Its 375,261 unrestricted non-PV move
cutoffs also matched the engine's own counter. The first move accounted for
83.94% of cutoffs. The other 16.06% had 1,324,711 prior sibling nodes
out of 5,014,041 total nodes.

| Eventual cutoff | Earlier sibling nodes | Share of total search |
|---|---:|---:|
| Second move | 405,069 | 8.08% |
| Third move | 249,410 | 4.97% |
| Fourth or later | 670,232 | 13.37% |

Quiet moves accounted for 1,127,725 of those nodes, including 783,532
where the picker lacked a TT move. The trial rewards quiet moves taking
a more valuable piece out of the attack of the opponent's last mover.
It ignores promotions by the opponent, treats minors as equals and uses
current occupancy. The attack mask is an ordering hint only.

| Bonus | First cutoff rate | Median node change | Changed best moves |
|---|---:|---:|---:|
| 0 | 83.94% | 0% | 0/20 |
| 4096 | 83.33% | +1.17% | 8/20 |
| 32 | 84.26% | −16.06% | 6/20 |

On the 80 other positions from the same Sable match, the smaller bonus
reduced the median node count by only 0.18%. It searched fewer nodes in
41 positions and chose a different move in 14. The first cutoff rate
slipped from 82.38% to 82.22%. Total nodes fell from 17,701,422 to
15,652,857. The three largest savings contributed 1,353,726 of the
2,048,565 node difference. Treat the effect as position-dependent.
This comparison used a single thread, cold TT, Fast Root and 128 MiB
hash. No wall time comparison was attempted.

The [32-point variant](light.patch) then played the same Release control
with Fast Root on both sides, one thread and 128 MiB hash per engine.
The first 128 games scored 42 wins, 55 draws and 31 losses (54.30%,
LLR +0.83) at 0.5 + 0.005. One game reached adjudication. This screen
overlapped the node benchmark. Confirmation uses separate opening pairs
at 0.75 + 0.01 with eight concurrent games. Both use a 100 ms allowance
and logistic SPRTs for 0 versus +20 Elo, alpha and beta 0.05.

Confirmation finished at 118 wins, 179 draws and 87 losses (54.04%,
+28.11 ±26.41 Elo, LLR +1.97). One game reached adjudication. The PGN
checks passed for both runs. There were no time losses. The two samples
used different clocks and their LLRs are reported separately. Neither
reached ±2.94. Keep this candidate for a longer test at the intended
thread count. All three builds passed the 153-test suite.

## Reproduction

Use an empty build/ordercost directory. The scripts use the existing
build/tree/shape.json, build/drive/combined-sable/games.pgn and books in
build/stride. The two play commands require fastchess. Run from the
repository root with the Release toolchain and test tablebases configured.

```sh
set -eu
python3 -B -m experiments.ordercost.probe
build/ordercost/meter-tests
python3 -B -m experiments.ordercost.run
python3 -B -m experiments.ordercost.escape
build/ordercost/escape-tests
build/ordercost/light-tests
python3 -B -m experiments.ordercost.check
python3 -B -m experiments.ordercost.holdout
sh experiments/ordercost/play.sh screen light base
sh experiments/ordercost/play.sh confirm light base
python3 -B -m experiments.stride.verify build/ordercost/*-*-*/
```
