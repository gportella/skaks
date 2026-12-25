# Search decision experiments

These are isolated patches against the release sources. The trial binary tests quiet history and root search. The probe binary replays decisions offline. None of the audit logging runs during games.

## Replaying a decision

A probe search samples a Skaks turn in the first 30 moves after book from each selected game against Sable. It uses the FEN alone, depth seven, a fresh 8 MiB hash and one thread. The initial search records candidates for four types of pruning. For each kind, the script samples uniformly without replacement within the position, up to the requested count. Each selected decision gets its own fresh search. The event index, position key, move, depth, rank, node count, alpha and other recorded features must match before the result is accepted.

The replay searches a skipped move at the normal child depth or rechecks a reduced fail-low at full depth. It uses a one-point window around alpha, with the usual selective search below the child. No second sample is taken after this intervention. A reversal means that the recheck exceeded the local alpha bound. It need not change the root move and does not establish a lost game. Rank counts moves actually searched plus one, so multiple skipped moves at one node can all have rank one.

The pilot used the first 40 game records and up to four samples per kind. The follow-up used records 51–100 and up to six per kind. Different games can share an opening. Sampling caps make these results descriptive of the selected positions rather than a frequency estimate for all search nodes.

## Variants

- **Carry** retains only the quiet from/to history matrix on the search coordinator. Scores are halved before the next search and workers reset on a new game. Countermoves and continuation history start fresh.
- **Adaptive** orders root quiet moves by prior subtree cost from depth six. It protects the leading moves, promotions, captures, checks and aspiration retries. Once alpha has risen, the threshold for trying a narrow window depends on best-move stability. A stable root can reduce late quiet challengers with nonpositive history from depth seven. An improving probe requires verification.
- **First** changes the SEE capture filter to wait until one move has been searched at the node. It keeps the original SEE threshold thereafter. The patch lives with the [budget harness](../budget/first.patch).
- **Equal** uses the existing UCI option to lower the shallow capture threshold from 10 to zero, including after the first move.

## Reproduction

Run from the repository root with a Ninja release, Fastchess, python-chess, the combined Sable game PGN and the opening files from the [budget study](../budget/README.md). Use fresh output directories. Each match has one thread and 32 MiB hash per side. The first screen and external comparison use the same frozen controls as the budget study. The separate confirmation includes the mate-in-one change on both sides. The earlier control is reconstructed by reversing cutquiet.patch and then first.patch. The intermediate version with the capture safeguard alone is called previous. Fixed-node results do not establish clock strength.

```sh
python3 experiments/decisions/build.py control
python3 experiments/decisions/build.py previous
python3 experiments/decisions/build.py cutquiet
python3 experiments/decisions/build.py trial
python3 experiments/decisions/build.py probe
python3 experiments/decisions/build.py guard
python3 experiments/decisions/verify.py
python3 experiments/decisions/audit.py 40 4 0
python3 experiments/decisions/audit.py 50 6 50
python3 experiments/decisions/report.py build/decisions/audit-{0-40-4,50-50-6}.csv
bash experiments/decisions/play.sh carry 12000
bash experiments/decisions/play.sh adaptive sable
python3 experiments/budget/build.py first
python3 experiments/decisions/guard.py
bash experiments/budget/play.sh first base 12000
bash experiments/budget/play.sh first sable 60000
bash experiments/decisions/equal.sh
bash experiments/decisions/confirm.sh
python3 experiments/decisions/book.py
bash experiments/decisions/clock.sh
python3 experiments/budget/report.py budget/base-sable-60000 decisions/adaptive-sable
python3 experiments/budget/report.py budget/base-sable-60000 budget/first-sable-60000
```

## Audit results

| Decision | Pilot reversals | Follow-up reversals |
| --- | ---: | ---: |
| Reduced move failed low | 1 / 160 | 2 / 294 |
| Late quiet pruned | 1 / 160 | 9 / 294 |
| Futility prune | 1 / 160 | 0 / 294 |
| SEE prune before searching a move | 13 / 22 | 32 / 59 |
| SEE prune after searching a move | 2 / 138 | 4 / 229 |

The pilot and follow-up comprise 1,810 single-decision rechecks. In the follow-up, all 59 pre-search SEE skips had an exchange score of zero. The normal shallow capture threshold of 10 discards these exchanges. Reversals occurred in 18 different follow-up positions. Median recheck cost in this group was three nodes. Later equal exchanges reversed 4 of 23 times. Other later SEE skips reversed 0 of 206 times.

The first version of the pilot summary accidentally compared the recheck with move rank. The corrected report reads alpha by field name and independently checks the saved classification. All 640 pilot events and recheck scores were reproduced on rerun.

## Game results

| Experiment | Opponent | Budget per side | W / D / L | Score |
| --- | --- | ---: | ---: | ---: |
| Carry | Release | 12,000 | 35 / 31 / 34 | 50.5% |
| Equal | Release | 12,000 | 35 / 37 / 28 | 53.5% |
| First, screen | Frozen Ponder | 12,000 | 35 / 41 / 24 | 55.5% |
| First, SPRT | Release | 12,000 | 74 / 52 / 40 | 60.24% |
| First, clock | Release | 1 s + 10 ms | 37 / 38 / 25 | 56.0% |
| Frozen Ponder | Sable | 60,000 | 15 / 40 / 45 | 35.0% |
| Adaptive | Sable | 60,000 | 16 / 39 / 45 | 35.5% |
| First | Sable | 60,000 | 18 / 33 / 49 | 34.5% |

The logistic SPRT tested 0 against +20 Elo at 5% error targets. Fastchess accepted H1 with LLR +2.95 at the +2.94 boundary. The PGN contained one extra unpaired game, excluded from the count. The 83 complete opening pairs were disjoint from the initial screen. The observed score at this stopping point is not a calibrated Elo estimate.

At 60,000 nodes, the 95% paired bootstrap intervals for the change against Sable were −10 to +10 percentage points for Adaptive and −9.5 to +8.5 for First. Both include zero. Median depth over the first ten moves per side after book was eight for the control, nine for Adaptive and eight for First.

The First guard is now in the local release. Its clock match used 50 opening pairs excluded from both the First screen and confirmation. There were no time forfeits. The paired 95% bootstrap interval was 49–63%, so timed improvement is still uncertain. The other policies remain experimental.

The guard check compared 20 cold book exits through depth seven. The original search recorded 5,193 eligible SEE skips before any move had been searched and 16,649 later skips. The guarded version recorded zero early skips and 16,369 later ones. The rebuilt release and the tested binary matched on all 20 searches, including scores, node counts and PVs.

## Which pruning decisions change the move played?

The second audit uses the version with the first-move safeguard. It draws one position from each of the 100 games played by that version against Sable. The first 60 records were used to identify patterns. The remaining 40 were checked separately. For each FEN we sample up to six decisions in each of four categories. A cut node is a position where the search expects one move to be good enough to end the search of that branch.

| Skipped move | Local reversals, first 60 | Local reversals, remaining 40 | Changed root moves across both |
| --- | ---: | ---: | ---: |
| Equal exchange | 46 / 316 | 40 / 195 | 12 / 86 |
| Negative exchange | 7 / 354 | 4 / 240 | 1 / 11 |
| Late quiet at a cut node | 12 / 360 | 4 / 240 |  |
| Other late quiet | 1 / 360 | 0 / 240 |  |

The two quiet categories together produced three changed root moves in 17 local reversals. Among equal exchanges in the follow-up, 33 of 98 cut-node samples reversed compared to 7 of 97 other samples. Repeated positions are possible, and the per-category sampling cap means the proportions cannot estimate whole-engine error rates.

For each of 114 reversals, a second replay bypasses only that one pruning decision. Normal search resumes at the same node, so a different filter can still reject the move. The recorded prefix must match exactly. At depth seven, only 16 interventions changed the root move. These represent 14 distinct move comparisons in 11 positions.

Stockfish 18 evaluated each candidate and original move separately with a fresh hash, one thread and a fixed budget per move. At 400,000 nodes, six of the 14 distinct comparisons favored the candidate, seven favored the original, and one was tied. Three candidates improved by at least 30 centipawns and three worsened by at least 30. These search scores are approximate. The sample is useful for diagnosing decisions, not estimating playing strength.

### Five screens against the release with the capture safeguard

Each screen used the same 50 opening pairs, 12,000 nodes per move, one thread and 32 MiB hash per engine. Scores count draws as half. Intervals are paired 95% bootstrap intervals. The best screen was selected for a separate sequential test, so its initial score may overstate the effect.

| Change | Wins / draws / losses | Score | Interval |
| --- | ---: | ---: | ---: |
| Allow all equal exchanges | 31 / 39 / 30 | 50.5% | 44.5–56.5% |
| Allow equal exchanges immediately after one searched move | 32 / 33 / 35 | 48.5% | 41.5–55.5% |
| Allow equal exchanges at expected cutoffs | 33 / 31 / 36 | 48.5% | 41.5–55.5% |
| Allow equal exchanges with one ply remaining | 37 / 31 / 32 | 52.5% | 46–59% |
| Raise the late quiet move limit by two at expected cutoffs | 36 / 38 / 26 | 55.0% | 48.5–61.5% |

### Reproduction

Use the release with the first-move safeguard as the reference. The guard binary from the earlier study is required. The review script uses the Stockfish executable on PATH. The sequential test uses the separate confirmation book from the budget study.

```sh
python3 experiments/decisions/audit.py 60 6 0 --stratify
python3 experiments/decisions/audit.py 40 6 60 --stratify
python3 experiments/decisions/strata.py build/decisions/guard-audit-*.csv
python3 experiments/decisions/build.py propagate
python3 experiments/decisions/propagate.py build/decisions/guard-audit-*.csv
python3 experiments/decisions/review.py build/decisions/guard-audit-*.csv.root
for variant in second cutsee lastsee cutquiet
do
  python3 experiments/decisions/build.py "$variant"
done
for variant in even second cutsee lastsee cutquiet
do
  sh experiments/decisions/screen.sh "$variant" 12000
done
sh experiments/decisions/cut-confirm.sh
sh experiments/decisions/screen.sh cutquiet sable
python3 experiments/decisions/book.py --cutquiet
sh experiments/decisions/cut-clock.sh
python3 experiments/decisions/fresh.py
sh experiments/decisions/fresh.sh previous
sh experiments/decisions/fresh.sh cutquiet
python3 experiments/budget/report.py decisions/previous-fresh decisions/cutquiet-fresh
python3 experiments/budget/report.py budget/first-sable-60000 decisions/cutquiet-sable
```

### Confirmation of the quiet move limit

The new local release retains the capture safeguard and increases the late move limit from 3/6/9 to 5/8/11 at expected cutoffs with 2/3/4 plies remaining. Other pruning rules still apply. The 100-game screen did not contribute to the SPRT.

| Test | Previous score | New W / D / L | New score | Comparison |
| --- | ---: | ---: | ---: | --- |
| Self-play, 12,000 nodes, 177 new pairs | 50% reference | 139 / 112 / 103 | 55.08% | LLR +2.98, accepted H1 |
| Self-play, 1 s + 10 ms, 50 new pairs | 50% reference | 30 / 38 / 32 | 49.0% | 95% score interval 42–56% |
| Sable, 60,000 nodes, audit openings | 34.5% | 22 / 45 / 33 | 44.5% | +10 points, 95% interval +0.5 to +19.5 |
| Sable, 60,000 nodes, fresh openings | 32.5% | 18 / 41 / 41 | 38.5% | +6 points, 95% interval −4 to +16 |

The sequential test used logistic hypotheses 0 and +20 Elo, 5% error targets and boundaries ±2.94. All 354 games were verified as complete pairs. At 60,000 nodes, both versions reached median depth eight and selective depth 18 in their first ten moves after book on the fresh openings. The fresh sample had 13 fewer losses and one fewer win. It supports further investigation of defense. The fresh comparison and clock match are inconclusive.

The regression check compared all reported iterations at depth seven on 20 positions. The release matched the game-tested cutquiet binary. All 137 release tests passed.
