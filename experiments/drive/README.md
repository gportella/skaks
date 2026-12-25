# Search efficiency and serial setup

The engine change reuses the coordinator in a one-thread engine, with zero helpers. The coordinator resets its board, accumulator stack, correction history and cancellation flag before each search. The NNUE allocation and its piece-square accumulator caches live until the engine is destroyed or the thread count changes. No game-specific search scores or move preferences are deliberately carried over. Direct calls to `search_position` still use temporary state.

## Reproduce

Run from the root with a Ninja release under `build/release`, the original `1b1751e` executable at `build/skaks`, and the [Sable comparison](../sable/README.md) binaries, opening book and baseline games in place. Requires python-chess and Fastchess. Use fresh match output directories and run one tournament at a time.

```sh
cmake --build build/release --target skaks chess_engine_tests
ctest --test-dir build/release --output-on-failure
python3 experiments/drive/verify.py
python3 experiments/sable/build.py drive
python3 experiments/drive/screen.py
bash experiments/drive/match.sh tuned release
bash experiments/drive/match.sh shallow release
python3 experiments/drive/holdout.py
bash experiments/drive/match.sh tuned sable
bash experiments/drive/match.sh tuned confirm
python3 experiments/drive/report.py tuned-release shallow-release tuned-sable tuned-confirm
```

The timing script alternates engine order across successive positions from the original match, discards the first ten observations per budget for latency, and checks legal moves, scores, PVs, reported depths and node counts. It includes a terminal position where both engines must return a null move. In one run all 628 response pairs agreed. Median end-to-end times were 405 versus 396 microseconds at 100 nodes and 5,555 versus 5,489 microseconds at 10,000 nodes. These small differences are sensitive to machine load.

## Experimental pruning

The patch is for a separate, single-thread test binary. It reads parameters at search start. The normal executable has no parameter file dependency. In order, the seven settings are the shallow reverse futility slope, the discount for improving positions, the depth-one quiet margin, the first move number eligible for capture reductions, the null-move surplus threshold, root PVS and protection of the first searched quiet candidate from forward futility. Zero disables each experimental feature. The shallow rule checks for legal moves before pruning, limits itself to non-PV null windows outside check and excludes mate scores. The capture test excludes checks, promotions, king moves, cached moves, PV nodes and captures of more valuable pieces. A reduced move beating alpha goes through the normal verification path.

A small simultaneous perturbation (SPSA) pilot shuffled 1,000 local tactics with seed 927. At each of 32 steps it compared opposing perturbations on the same 20 puzzles at 9,000 nodes each. The objective was the number of correct first moves. The final ten centers were averaged and rounded. The other 360 puzzles were screened at 12,000 nodes. These positions were held out of this pilot only and have been used in earlier engine development.

| Variant | Hits / 360 | Mean depth |
| --- | ---: | ---: |
| Control | 356 | 5.10 |
| Shallow only | 359 | 5.85 |
| First move protection only | 356 | 5.11 |
| Root PVS only | 338 | 7.17 |
| Capture reduction only | 356 | 5.10 |
| Null move adjustment only | 356 | 5.10 |
| Tuned combination | 358 | 5.76 |
| Tuned plus root PVS | 347 | 7.66 |

The tuned settings were `71 28 71 3 136 0 1`. Only three batches produced a nonzero objective difference. These values are a candidate for matches, with little evidence for any individual parameter. The root PVS experiment shows why nominal depth alone is a poor objective.

Self-play uses 0.5 seconds plus 5 ms, one thread and 32 MiB hash per engine, four concurrent games, a 100 ms timeout allowance, 16 book plies and both colors. The logistic SPRT compares 0 and +20 Elo with 5% error probabilities. Screening uses the original release, up to 80 pairs and seed 310874. The Sable match uses the same 50 pairs and settings as the original 1 second plus 10 ms comparison. Confirmation uses the coordinator-only build, so both sides share the setup change. It excludes all opening layouts used in the two screens, leaving 391 for up to 320 pairs with seed 684352.

## Match results

| Candidate | Opponent | W / D / L | Score | LLR | Result |
| --- | --- | ---: | ---: | ---: | --- |
| Shallow | Original | 63 / 53 / 44 | 55.94% | +1.19 | Capped |
| Tuned | Original | 64 / 55 / 41 | 57.19% | +1.77 | Capped |
| Tuned | Coordinator on fresh openings | 150 / 132 / 106 | 55.67% | +2.96 | Passed +2.94 |

The confirmation includes four consecutive time losses for the candidate. Removing those two opening pairs gives 56.25% over 384 games. The shallow screen had four forfeits and scored 55.84% over 154 games after dropping affected pairs. The tuned screen had none. The SPRT uses the full results. Its upper hypothesis is a test parameter and does not establish an exact rating gain.

The timed Sable runs were unreliable. The first scored 38% with 12 forfeits and 35.12% on the remaining 84 games after dropping affected pairs. In the rerun Sable lost 66 games on time. Discard both runs for strength comparisons. The fixed-node test below uses 12,000 nodes per engine per move with a large backup clock. It controls the search budget within Skaks. Engines can count nodes differently.

```sh
bash experiments/drive/match.sh release nodes
bash experiments/drive/match.sh tuned nodes
python3 experiments/drive/report.py tuned-nodes
python3 experiments/sable/build.py guard
python3 experiments/sable/replay.py release tuned guard
python3 experiments/drive/compare.py "$(command -v stockfish)"
python3 experiments/drive/compare.py "$(command -v stockfish)" guard
python3 experiments/drive/ablate.py
```

The replay uses the 28 positions from the earlier Sable loss study. Stockfish 18 independently searched each differing child for 120,000 nodes with one thread and 32 MiB hash. At 60,000 Skaks nodes the tuned version gained at least 50 centipawns in six positions and lost at least 50 in three. At 240,000 nodes that became five gains and six losses. The sample was selected from release mistakes, so this is a diagnostic.

In round 42 at ply 54 the original found 28.Nxe4 at both budgets. Tuned played 28.Rxg8+ and 28.Rf1 respectively. Removing shallow reverse futility restored 28.Nxe4 both times. This isolates an interaction in one position. The guard experiment disables shallow reverse futility immediately after captures.

Use `experiments/drive/skaks-tuned` with one thread to try the experimental UCI engine after building drive. It sets the tested values and disables the opening book. The standalone drive binary defaults to all experimental features off.

The capture guard still missed 28.Nxe4 at both budgets. It recovered 13 and 14 of the 28 reference moves respectively and remains experimental.

| Skaks vs Sable at 12,000 nodes | W / D / L | Score | Paired bootstrap 95% interval |
| --- | ---: | ---: | ---: |
| Original | 28 / 40 / 32 | 48% | 40–56% |
| Tuned | 31 / 48 / 21 | 55% | 48–62% |

Neither match had forfeits. The paired change was +7 percentage points with a 95% interval from −2.5 to +16.5. This is a promising screen. It does not show a reliable win over Sable or measure timed strength.

## Selective depth

The updated search tracks the maximum root-relative ply across iterations, aspiration retries, quiescence and collected helper results. It retains the maximum when a final partial iteration is interrupted. The UCI layer still floors the displayed number at the nominal depth. The experimental leaf patch compares two node conventions and a bounded two-ply singular extension. These options are absent from the normal release.

```sh
python3 experiments/sable/build.py leaf
python3 experiments/drive/depth.py release new unique double sable
python3 experiments/drive/depth.py --six new unique
DEPTH_NODES=400000 python3 experiments/drive/depth.py unique double
```

Mean results on the first 20 holdout book exits at 60,000 reported nodes, one thread and 32 MiB hash per engine follow.

| Engine | Completed depth | Final seldepth |
| --- | ---: | ---: |
| Original | 7.30 | 16.20 |
| Corrected reporting | 7.30 | 17.05 |
| Count depth-zero handoff once | 8.00 | 17.40 |
| Also allow double singular extension | 8.00 | 17.40 |
| Sable 3.0.0 | 11.35 | 20.15 |

Skaks counts both the depth-zero negamax call and the quiescence entry at the same position. Sable enters quiescence directly. At fixed depth six the two Skaks conventions gave identical PVs, scores and selective depths on all 20 positions. Mean node counts were 28,682.75 and 20,495.15. Counting once lets the engine do more work at a fixed node limit and cannot be interpreted as a speedup.

At 400,000 nodes with single-count leaves, enabling the extra singular ply changed mean depth from 11.45 to 11.50 and selective depth from 23.15 to 23.25. This tests a conservative variant only. It requires depth nine, a lower-bound TT entry within three plies of the current depth, a non-mate score, a node within five plies of the root and an exclusion score at least 81 points below the usual singular threshold. No playing-strength conclusion follows from this depth test.

## Root scouts and history

Build these after generating the holdout book and Sable loss study. Each experimental executable runs one search thread. The screen uses the previously selected pruning settings and varies the root search. A scout uses a narrow score window to determine whether a candidate can beat the current best move. A positive result triggers the existing full-window verification.

```sh
python3 experiments/sable/build.py scout history
python3 experiments/drive/scout.py
bash experiments/drive/scout-match.sh 3
python3 experiments/drive/report.py scout-3-match
python3 experiments/drive/history.py
```

The stable condition requires depth four or greater, an improved alpha, no check, no restricted search and no aspiration retry. Late quiets must be at least the fourth move and exclude captures, promotions, king moves and checks. Protected scouts search the child as a PV node, retaining its safeguards against pruning. The tactical screen uses the same 360 puzzles as before at 12,000 nodes, plus the 28 Sable loss positions at 60,000 nodes, both with 4 MiB hash. Each position starts a new game. These are development samples. The paired match compares mode 3 to mode 0 using the same executable and 32 MiB hash, 12,000 nodes a move and both colors of 50 openings.

The history probe records the number of eligible quiet moves, positive scores, maximum score, scores above 8,000 and the number of reductions changed by each divisor relative to removing the direct history discount. It projects the alternative divisors on the same baseline search tree before running them separately. History also affects ordering and the expected cutoff adjustment. This probe leaves those effects in place.

For the first 20 opening positions at 60,000 nodes, 18,581 of 148,106 eligible moves had positive history. The largest score was 4,509. The additional discount above 8,000 never applied. On this tree the direct term changed 22, 786, 2,416 and 5,539 integer reductions at divisors 8,000, 1,024, 256 and 64 respectively. These counts describe the opening sample only. The history experiment uses 32 MiB hash. Do not compare its loss counts directly to the 4 MiB scout screen.

To inspect the 28.Nxe4 regression at 60,000 and 240,000 nodes with 32 MiB hash, run `python3 experiments/drive/defense.py`. Only mode 5 recovered the defense at 240,000 nodes. All six missed it at 60,000.

| Mode | Root scout policy | Hits / 360 | Mean depth | Sable reference moves / 28 | Mean depth on losses |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 | Off | 358 | 5.76 | 13 | 8.14 |
| 1 | Unrestricted | 347 | 7.66 | 12 | 9.11 |
| 2 | Stable late quiets | 359 | 6.66 | 14 | 8.71 |
| 3 | Stable late quiets, protected | 358 | 5.80 | 13 | 8.21 |
| 4 | All protected | 358 | 5.85 | 13 | 8.32 |
| 5 | Stable | 359 | 7.23 | 14 | 9.21 |

| History divisor | Opening depth | Changed moves / 20 | Reference moves / 28 |
| ---: | ---: | ---: | ---: |
| 8000 | 7.30 | 0 | 13 |
| 1024 | 7.20 | 3 | 14 |
| 256 | 7.30 | 6 | 14 |
| 64 | 7.30 | 6 | 15 |

The history screen varies one parameter at a time with root scouts off. The two additional matches at 64 are a small difference on a sample of known losses. No history value has been promoted.

Each comparison used the same 50 opening pairs against mode 0. The score intervals are 95% paired bootstrap intervals. No clock forfeits occurred. All four include 50%, so no variant qualified for promotion.

| Change | W / D / L | Score | Interval |
| --- | --- | ---: | --- |
| Mode 2 | 29 / 38 / 33 | 48% | 40–56% |
| Mode 3 | 31 / 43 / 26 | 52.5% | 46.5–58% |
| Mode 5 | 24 / 41 / 35 | 44.5% | 37.5–51.5% |
| History divisor 64 | 31 / 37 / 32 | 49.5% | 42–57% |

Run the match script with 2, 5 or history64 instead of 3 for the other comparisons.

## Quiet pruning experiments

These experiments used the tuned pruning combination before the horizon and mate changes. Run `python3 experiments/sable/build.py quiet`, then `python3 experiments/drive/quiet.py`. The quiet mode is a bit mask. Bit 1 spares quiet checks from late-move and futility pruning. Bit 2 counts only non-capturing, non-promoting moves against the late-move budget and protects the first such candidate from futility. Bit 4 exempts moves with continuation score at least 9 and history at least 16. Bit 8 permits two more moves in improving positions and one fewer otherwise, with an additional slot for history of at least 64.

| Mode | Hits at 12k / 49 | Quiet hits / 37 | Hits at 60k / 49 | Quiet hits / 37 |
| --- | ---: | ---: | ---: | ---: |
| 0 | 21 | 13 | 37 | 30 |
| 1 | 21 | 13 | 35 | 27 |
| 2 | 21 | 13 | 35 | 26 |
| 4 | 21 | 13 | 33 | 26 |
| 8 | 25 | 17 | 36 | 28 |
| 6 | 21 | 13 | 35 | 27 |
| 9 | 23 | 15 | 37 | 29 |
| 15 | 24 | 16 | 38 | 30 |

At 12,000 nodes, mode 8 scored 29 wins, 33 draws and 38 losses against mode 0 (45.5%, paired 95% interval 39–51.5%). Mode 9 scored 30/37/33 (48.5%, interval 41–56.5%). Reproduce using the scout match script with quiet8 and quiet9. These screens do not support changing the defaults.

## Horizon and mate changes

Skipping redundant king-safety checks at depth zero and one and the redundant history reset preserved the complete results of the 628 original UCI probes, including selective depth. The comparison used the pre-change release with the reporting fix. Timings under concurrent load were inconsistent.

In quiescence, a negative exchange score used to discard 1.Qxg8+ Rxg8 2.Nxf7# in the position from `SeesMatingSacrificeWithNegativeExchange`. Checking captures now survive that filter. The new regression test failed before this change and passes afterward. A separate 100-game, 12,000-node screen against the previous build scored 31/33/36 (47.5%, interval 40–55%). On the first 160 additional development positions, hits moved from 131 to 132 at 12,000 nodes and from 142 to 141 at 60,000. The reason for keeping this change is the demonstrated tactical correction. There is no established playing-strength gain.

Mate-distance pruning returns a bound when even immediate loss or a win on the next move would fall outside the requested window. It leaves the root unrestricted. Save the build after the capture correction as `build/drive/before-mate-distance` and use `python3 experiments/drive/mate.py` after rebuilding with mate-distance pruning. This comparison uses one thread, 32 MiB hash and depth five on 30 mate-in-two and 30 mate-in-three positions sampled with seed 1837.

| Set | Old nodes | New nodes | Correct first moves and mate lengths in both |
| --- | ---: | ---: | ---: |
| Mate in two | 269,676 | 19,163 | 30/30 |
| Mate in three | 355,331 | 220,698 | 29/30 |

Every move and mate score agreed. Of the 60 positions, 59 consumed fewer nodes and one used the same number. Both builds found the missed puzzle f0qcA at depth seven. This speed comparison only describes the forced mate sample.

The build before integrating tuned pruning averaged depth 7.30 and selective depth 17.30 on the same 20 book positions at 60,000 nodes. Its node accounting is unchanged. The earlier 17.05 measurement isolates the reporting change.

## Games with the updated release

The updated release scored 33 wins, 39 draws and 28 losses against Sable 3.0.0 at 12,000 nodes per move, with no forfeits. Its 52.5% score compares with 48% on the original release. The paired 95% bootstrap interval for the change spans −3.5 to +12.5 percentage points. Neither superiority over Sable nor an improvement over the original follows from this sample alone.

The combined candidate applies the earlier tuned pruning settings to the release with corrected depth reporting, horizon cleanup, checking capture protection in quiescence and mate-distance pruning. Use the same binaries on both sides for the entire match. The book generator draws from a past clock experiment and excludes opening layouts in the earlier Sable and tuning match book. Each opening is played in both colors. The fixed-node test measures search decisions at 12,000 nodes a move and leaves time management untested. The wide fallback clock is a safeguard against host delays.

```sh
python3 experiments/sable/build.py installed-base combined
cp build/chase/installed-base build/drive/installed-base
python3 experiments/drive/game_book.py
bash experiments/drive/combined.sh
python3 experiments/drive/report.py combined-games
```

## Promoted combination

The fixed-node logistic SPRT tested 0 against +20 Elo, with 5% error probabilities. It stopped at LLR +2.95 against +2.94 after 64 pairs. Skaks scored 64 wins, 36 draws and 28 losses (64.06%). Fastchess also wrote a single unpaired win from round 65. The official result excludes it. The early stop and the small sample make this an unreliable estimate of the size of the gain.

The combined search is now the default. The paired test compared it to the release immediately before integrating tuned pruning. The build script reverses the combined patch on a temporary source copy for the previous control and historical search experiments. Earlier screens predate the quiescence and mate fixes and their exact results require their original builds.

The rebuilt release matched the tested binary on 628 move, score, node, depth, selective depth and PV checks. Across the 20 opening positions it averaged depth 7.30 and selective depth 16.75 at 60,000 nodes. The unmodified node accounting is shared with the control.

Against Sable 3.0.0, Skaks scored 39 wins, 38 draws and 23 losses at 12,000 nodes per move. The 58% score has a 50–66% paired bootstrap interval. The change from the original release was +10 percentage points (interval 0 to +19.5). These 50 opening pairs have been reused for development. The result does not establish a general rating advantage. Run `bash experiments/drive/match.sh combined nodes` and `python3 experiments/drive/report.py combined-nodes` with the original release-nodes data available.

The separate timed comparison against Sable used 1 second plus 10 ms a move with one thread and 32 MiB hash per side. The promoted version scored 21 wins, 31 draws and 48 losses, or 36.5%. There were no time forfeits. The change from the original release's timed score of 38% has a paired interval of −12 to +9 percentage points. Neither the two node counters nor the two time managers are equivalent. The timed and fixed-node results must be reported separately.

For the first 20 moves per side after book, Skaks reached median depth 8, used 38 ms and reported 64,042 nodes. Sable reached depth 13, used 47 ms and reported 59,426 nodes. These are separate medians. Changing the budget from 12,000 nodes to a clock changes both search size and time allocation. The difference in results cannot isolate either cause. Run `python3 experiments/drive/clock.py` for the summary.

The direct timed comparison of the installed Ponder binary to the pre-update backup used the same time control, one thread per engine, no pondering, and 50 opening pairs. The new build scored 36 wins, 31 draws and 33 losses with no forfeits. The 51.5% score has a 95% paired bootstrap interval from 44% to 59%. This result is inconclusive for clock strength. Reproduce with `bash experiments/drive/ponder-match.sh` and `python3 experiments/drive/report.py ponder-match`.
