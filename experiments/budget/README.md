# Search budgets and interrupted iterations

## What the games measure

All games use Fastchess with one thread per engine, 32 MiB hash, no pondering, 16 book plies and both colors per opening. The external opponent is Sable 3.0.0. The control is the Ponder release after the [combined search changes](../drive/README.md). Binaries were frozen before the immediate mate and UCI changes described below.

Scores include half a point per draw. The intervals for fixed samples use 10,000 bootstrap resamples of entire opening pairs. Comparisons across budgets resample the difference within each matched opening. These openings have been used for development. Each engine has its own node accounting, so fixed nodes do not represent equal computation.

## Where the losses arise

In the earlier 1 s + 10 ms match, 24 of 48 losses showed a sustained Sable edge starting by the 20th move per side after book and 38 by the 30th. In 21 Skaks wins the equivalent counts were 8 and 11. The marker is the start of six consecutive plies on which both engines scored the eventual winner at least +1.00 from the winner's perspective. Scores are engine reports, not a verdict on which move lost the game. One Skaks win never reached that threshold.

| Moves per side after book | Median Skaks nodes | Median Sable nodes |
| --- | ---: | ---: |
| 1–10 | 77,825 | 74,798 |
| 11–20 | 53,382 | 46,310 |
| 21–40 | 38,977 | 19,134 |
| 41–60 | 31,390 | 11,264 |

## Using a completed child from an interrupted iteration

The experimental single-thread search keeps a candidate only after a root child returns inside the current alpha-beta window. It clears the candidate on each retry and excludes MultiPV, restricted roots, root reductions and previously reported mates. An interruption can replace the prior move and PV without claiming that the deeper iteration finished. The experiment is isolated in save.patch.

A cold replay of 97 positions from the timed games sampled one Skaks decision per game at a round-dependent offset. Three games ended before that offset. At 12,000 nodes, a median 25.1% of nodes followed the last completed depth and 7 moves changed. At 60,000 the figures were 21.3% and 6. Work on an interrupted iteration can still benefit the transposition table. The percentages do not quantify recoverable speed.

The initial 12,000-node screen against the frozen control scored 37 wins, 38 draws, 25 losses, or 56% (49–63%). The confirmation uses different opening positions with a logistic SPRT at 0 and +20 Elo, 5% error targets and a 300-pair limit. The screen does not contribute to the SPRT.

## Immediate mate

The search now ends a single-PV node or time budget after a completed iteration proves mate in one. Fixed-depth analysis still completes the requested iterations. Both UCI output paths report the deepest visited ply even when nominal depth exceeds it. In two mirrored mate-in-one positions the frozen build printed depth and seldepth 479 at 12,000 nodes. The rebuilt engine printed depth 1 and seldepth 2. At explicit depth 12 it printed depth 12 and seldepth 2. This saves redundant analysis at the end of a won game.

## Reproduction

Run at repository root with a Ninja release, Fastchess, python-chess and the opening files from experiments/drive. Use a fresh build/budget directory. For a replication with current sources, both sides will include the immediate mate change. For the historical comparison use the pre-fix binaries. The replay and mate scripts use a single thread.

```sh
mkdir -p build/budget
cp build/release/src/skaks build/budget/base
python3 experiments/budget/build.py save
python3 experiments/budget/mate.py
python3 experiments/budget/replay.py
bash experiments/budget/play.sh base sable 60000
bash experiments/budget/play.sh save base 12000
python3 experiments/budget/confirm.py
bash experiments/budget/confirm.sh
python3 experiments/budget/report.py drive/combined-nodes budget/base-sable-60000 drive/combined-sable
python3 experiments/budget/report.py budget/save-base-12000
python3 experiments/budget/turns.py drive/combined-nodes budget/base-sable-60000 drive/combined-sable
```

The report shows phase end, observation count, median depth, milliseconds, nodes and selective depth. Zero in the last column indicates missing data in historical games. Use Fastchess's final LLR for the sequential test.

## Results

The interrupted-search confirmation reached its 600-game cap with 211 wins, 224 draws and 165 losses, or 53.83%. LLR +2.65 remained between the bounds of −2.94 and +2.94. The test did not accept either hypothesis.

| Control against Sable | Wins | Draws | Losses | Score | 95% paired interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12,000 nodes | 39 | 38 | 23 | 58% | 50–66% |
| 60,000 nodes | 15 | 40 | 45 | 35% | 28–42% |
| 1 s + 10 ms | 21 | 31 | 48 | 36.5% | 28.5–44.5% |

From 12,000 to 60,000 nodes the score changed by −23 percentage points (−33.5 to −11.5). The timed score was 1.5 points above the 60,000-node score (−8.5 to +11.5). The gap persists without short deadlines. The tests cannot isolate a single cause.

## Root ordering and reductions from depth seven

The deep variant uses the release with the immediate mate fix. The base binary is the frozen Ponder release. Quiet challengers are sorted by descending node count from the previous iteration, preserving captures, promotions and the TT move in place. Once a move has raised alpha, late quiet moves can be reduced by one ply, or two plies beyond the twelfth move at a stable root of depth eight or more. A reduced move beating alpha gets a full-depth probe. The scout option uses a narrow window for challengers and repeats the search on a fail-high. Root checks and aspiration retries are excluded from both changes to search windows and reductions.

The first 20 opening exits of the confirmation book were searched cold with 240,000 nodes apiece. Depth and selective depth are means. The last column counts positions reaching selective depth 24. No engine completed depth 24 in this sample.

| Setting | Depth | Selective depth | Median nodes to depth 8 | Sel ≥ 24 |
| --- | ---: | ---: | ---: | ---: |
| Base | 9.75 | 21.25 | 69,856 | 1 |
| Order only | 9.90 | 20.95 | 67,863 | 2 |
| Order and reductions | 11.10 | 22.70 | 42,981 | 6 |
| Order and scouts | 10.95 | 22.40 | 37,789 | 7 |
| All three | 11.15 | 22.85 | 34,711 | 7 |
| Sable | 15.25 | 26.35 | 9,711 | 18 |

At fixed depth eight, the control recorded 56,576 first-move cutoffs out of 64,108 measured serial non-PV cutoffs (88.3%). The combined variant recorded 28,606 of 32,701 (87.5%). Across the 20 searches the total completed root probe cost fell from 1,442,502 to 736,114 nodes. Work credited to the winning move changed from 226,842 to 214,917 nodes. The trees differ, so these counts cannot establish ordering accuracy in isolation. The depth-six to depth-eight growth ratio spans a change of search policy and should not be extrapolated to depth 24.

```sh
python3 experiments/budget/build.py deep
python3 experiments/budget/depth.py 240000
python3 experiments/budget/depth.py 1000000 base deep sable
python3 experiments/budget/profile.py
bash experiments/budget/play.sh deep sable 60000
python3 experiments/budget/report.py budget/base-sable-60000 budget/deep-sable-60000
```

At one million nodes the control averaged 12.45 completed plies and 25.30 selective plies. The combined variant averaged 13.80 and 26.25, Sable 19.20 and 32.95. Selective depth reached 24 in 17, 18 and 20 positions respectively. No engine completed depth 24.

The combined variant scored 20 wins, 39 draws and 41 losses against Sable at 60,000 nodes, or 39.5% (32.5–47%). The paired change relative to the control was +4.5 percentage points (−7 to +16).

## Why the tree gets wide so early

Use audit.patch separately from deep.patch. With all switches off the instrumentation matched all eight cumulative depth counts and the chosen move of the frozen base in every position. Across 1,442,502 nodes through depth eight:

- 1,194,944 (82.8%) were spent on root moves after the first. Later moves can become the best move.
- 472,799 (32.8%) were inside late, non-checking quiet moves at depth one meeting the audit filter. The control's quiet move count limit applies at remaining depths two through four.
- 436,463 (30.3%) were handoffs to quiescence. The engine counts each such position in both negamax and quiescence. Removing that duplicate charge would leave 1,006,039 counts for the same work.
- 70,664 (4.9%) were inside internal iterative deepening probes. Disabling these also changes how often an internal reduction is taken.

These categories overlap. None is a direct estimate of elapsed time saved.

| Independent switch | Median nodes through depth eight | Different moves out of 20 |
| --- | ---: | ---: |
| Control | 69,856 | 0 |
| Disable internal iterative deepening | 63,007 | 8 |
| Prune selected quiets after five moves at depth one | 46,629 | 13 |
| Allow root scouts from the earliest eligible iteration | 32,280 | 11 |
| All three | 18,002 | 12 |

The last-ply experiment excludes principal variation nodes, check evasions, checking moves, captures, promotions, the TT move, countermoves, positive history, restricted searches and mate windows. The audit binary contains extra counters and check detection. Compare at fixed nodes only. The switch experiment trades search coverage for depth. Move changes alone do not measure error.

```sh
python3 experiments/budget/build.py audit
python3 experiments/budget/profile.py
python3 experiments/budget/depth.py 240000 audit
python3 experiments/budget/depth.py 1000000 audit
SKAKS_SKIP_IID=1 SKAKS_PRUNE_LAST=1 SKAKS_EARLY_SCOUT=1 bash experiments/budget/play.sh audit sable 60000
python3 experiments/budget/report.py budget/base-sable-60000 budget/audit-sable-60000
```

With all three audit switches on, mean depth and selective depth were 12.25 and 24.00 at 240,000 nodes, then 14.60 and 27.05 at one million. Selective depth reached 24 in 13 and 20 positions respectively. No position reached completed depth 24.

Against Sable at 60,000 nodes this variant scored 18 wins, 28 draws and 54 losses, or 32% (25–39%). The paired change versus the control was −3 points (−13.5 to +7). The sustained advantage marker in losses moved from a median of 29 moves after book in the control to 19.5 in the aggressive variant. The sets of losses differ, so this is descriptive only. No experimental move selection policy was promoted.
