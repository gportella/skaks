# Skaks Nova — search experiments

This research branch starts at 45b9730. Nova replaces the recursive negamax and move evaluation paths with templated PV and scout search, integer bounds, worker-local PV buffers, history updates on quiet cutoffs, internal reductions, late move reductions and full-depth verification. Quiescence owns the horizon node. A flat depth-one search from the initial position counts 21 nodes.

Nova retains the existing UCI driver, iterative deepening and aspiration loop, staged picker, NNUE, correction history, Syzygy probes, transposition table and Lazy SMP workers. The first milestone omits several release features including singular extensions and ProbCut. It does not import the separately generated ChecksNear ranking policy. The comparison measures the combined effect of this design. It does not isolate a particular heuristic. TT aging and shared static evaluations were deferred.

## First milestone comparison

The control was the byte-identical local ChecksNear release (SHA-256 prefix 9d7aea01c15f). Both engines used the same two SF18 networks, Fast Root Search, one thread and 128 MiB hash. Each timing position was preceded by a fresh game and one depth-one warm-up. Engine order alternated. Node totals are not directly comparable because the release counts the main-to-quiescence transition twice.

| Measure | Release | Nova |
| --- | ---: | ---: |
| Total time to depth 10 on 48 middlegames | 2.59 s | 3.74 s |
| Mean reported depth at 200 ms | 12.02 | 11.27 |
| Agreed with verified tactical moves at 100 ms | 78/84 | 77/84 |

Median paired time to depth 10 increased 26.6%. At depth 10 the engines differed on 19 moves. At 200 ms they differed on 16. The tactics are historical cases where the saved Stockfish and Obsidian lines and a confirmation analysis agree. They are a regression check only.

With both colors on 96 openings, Nova had 43 wins, 100 draws and 49 losses (48.44%). There were 191 normal terminations and one adjudication. This was 1 second + 10 ms per move with six concurrent games. The logistic 0 vs +20 Elo SPRT reached the game cap at −1.52, inside ±2.94. We have no evidence to promote the rewrite.

The match and timing binary (aa8c39e5d6ff) preceded the addition of opt-in profiling counters. The final build passed 156 tests and reproduced the same move, reported nodes and selective depth in all 48 depth-10 cases. Tactical results use the final build.

## Reproduction

Build the branch using the usual Release CMake configuration. Run the following with python-chess, Fastchess and the local lab inputs. The match command expects a fresh output directory and 16-ply opening lines.

```sh
lab=experiments/nova
python3 "$lab/bench.py" "$REF" "$NOVA" "$FENS" timing.json
python3 "$lab/tactics.py" "$REF" "$NOVA" "$PUZZLE_LAB" tactics.json
sh "$lab/match.sh" "$REF" "$NOVA" "$BOOK" match
python3 "$lab/verify_match.py" match "$BOOK"
```

Local inputs were build/frontier/fens.txt, build/puzzle-lab, and build/rank/fresh.pgn in the main checkout.

## Second milestone

First Nova (a8636af, executable 61c4e5456dcc) made 1,602,515 evaluation calls and 1,325,784 move generation calls across the first 24 depth-10 positions. Release made 1,110,814 and 700,664 respectively. These counters include work along different search trees.

Delaying the picker until after early cutoffs left all 24 moves and individual node counts intact. A pawn push or knight move off the king's rays can establish mobility cheaply outside check. Ambiguous positions still use legal move generation. Median time improved by 2–4% in two short samples. Linking the release ordering policy into this build raised median time by 24% in one screen.

An aggressive variant (92fa088b549c) combined earlier quiet reductions, reduced late trades, tighter SEE and futility pruning, and fewer check extensions. It saved 27% in median paired time relative to first Nova. It lost both match tests. Its median reported depth was 10 against first Nova's 9, so extra reported depth alone was a poor selection criterion.

The follow-up (bd54d8f9d259) instead keeps the first version's reductions and check extensions. It prunes some low-history quiets earlier in non-improving positions. From depth seven it can extend a legal TT move by one ply if every alternative falls short of a reduced threshold. The exclusion search bypasses the position's TT entry, early pruning and history updates at that node. The principal root move also survives loss of its TT entry. This build passed all 157 tests.

### Match conditions

The fast tests used 1+0.01, 128 MiB hash per engine, one thread, six concurrent games, and a logistic 0 versus +20 Elo SPRT with 5% error settings. Both controls faced each variant separately. Each comparison had a 158-pair cap, using entries 97–254 from fresh.pgn, in reverse order for the follow-up. All 158 final positions were unique and absent from milestone one. The slower check used the first 24 pairs from external.pgn, disjoint from fresh.pgn. No matches ran concurrently with builds or other matches. In the logs the reference is always named Release, including when it is first Nova.

| Candidate | Reference | Clock | W / D / L | Score | Final LLR | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Aggressive | First Nova | 1+0.01 | 10 / 64 / 26 | 42.00% | −2.96 | H0 |
| Aggressive | Release | 1+0.01 | 7 / 48 / 45 | 31.00% | −2.96 | H0 |
| Follow-up | First Nova | 1+0.01 | 78 / 170 / 68 | 51.58% | +0.12 | Inconclusive |
| Follow-up | Release | 1+0.01 | 62 / 181 / 73 | 48.26% | −3.05 | H0 |
| Follow-up | Release | 5+0.05 | 15 / 32 / 1 | 64.58% | +1.34 | Inconclusive |
| Follow-up | Release (replication) | 1+0.01 | 8 / 27 / 13 | 44.79% | −1.17 | Inconclusive |
| Follow-up | Release (replication) | 5+0.05 | 8 / 37 / 3 | 55.21% | +0.64 | Inconclusive |

H0 favors 0 over +20 Elo. It does not establish an exact rating difference. The follow-up's fast scores have approximate 95% margins of ±3.57 and ±3.38 percentage points when treating opening pairs as observations. The tests reuse openings across variants and should not be pooled. The first 5+0.05 sample ended with 12 won opening pairs, 11 tied and one lost. All 16 decisive games ended in mate. This prompted a separate replication using entries 25–48 from external.pgn at both clocks, with the same binaries and settings.

### Costs

On the same first 24 positions the aggressive variant used 1,117,414 evaluation calls and 664,659 move generation calls. The follow-up used 2,089,777 and 1,075,862. The extra evaluations outweigh cheaper move generation. The variants change several features at once, so these results cannot attribute the loss to any single parameter.

Across all 48 positions release took 2.77 s to reach depth 10 in total. The follow-up took 5.20 s, a median paired ratio of 1.76. On the last 24 positions alone the median ratio was 2.05. At 200 ms release averaged depth 11.88 and Nova 10.46. On 84 tactical positions release got 78 and Nova 79. In their fast games median reported depth was 9 for release and 8 for Nova. Some endings in both engines reported depths beyond 128, which makes the mean misleading.

On the replication openings Nova improved at the longer clock on 12 pairs, tied on seven and fell back on five. The mean paired difference of +10.42 percentage points has an approximate 95% margin of ±11.39 points. Across the two disjoint longer samples Nova scored 23 wins, 69 draws and four losses (59.90%). This is exploratory since the second test was chosen after seeing the first result. Keep release as the playing engine pending an independent longer-clock SPRT.

### Additional reproduction commands

Use the engine paths and local inputs described above. BOOK2 contains the last 158 opening lines in reverse order. LONG contains the first 24 external openings and REPEAT contains the next 24. Each directory must be new.

```sh
python3 "$lab/profile.py" "$FENS" "$FIRST" "$NOVA" "$REF"
python3 "$lab/screen.py" "$DEV24" screen.json "$FIRST" "$NOVA" "$REF"
ROUNDS=158 sh "$lab/match.sh" "$FIRST" "$NOVA" "$BOOK2" first-match
ROUNDS=158 sh "$lab/match.sh" "$REF" "$NOVA" "$BOOK2" release-match
TC=5+0.05 ROUNDS=24 sh "$lab/match.sh" "$REF" "$NOVA" "$LONG" long-match
ROUNDS=24 sh "$lab/match.sh" "$REF" "$NOVA" "$REPEAT" fast-repeat
TC=5+0.05 ROUNDS=24 sh "$lab/match.sh" "$REF" "$NOVA" "$REPEAT" long-repeat
python3 "$lab/verify_match.py" fast-repeat "$REPEAT"
python3 "$lab/verify_match.py" long-repeat "$REPEAT"
python3 "$lab/verify_match.py" first-match "$BOOK2"
python3 "$lab/verify_match.py" release-match "$BOOK2"
python3 "$lab/verify_match.py" long-match "$LONG"
python3 "$lab/game_depth.py" first-match/games.pgn release-match/games.pgn
```

## Third milestone

The candidate (57bd1c6d1a32) retains each worker's quiet history, continuation history and counter replies across root searches. New searches halve signed history scores. The new-game reset clears both ordering and correction data. Standalone searches still start cold.

The search limits accumulated extensions relative to the root depth. It can cut off on a sufficiently high alternative in singular verification. Compatible non-mate TT bounds influence pruning while correction history still learns against the original evaluation. Null-move reduction varies with depth and surplus. Shallow razoring reuses the raw evaluation and TT probe for a tactical check.

On the first 24 development positions M2 visited 2,433,780 nodes and made 2,089,777 evaluator calls. M3 visited 2,245,174 and made 1,888,281 calls. The median paired time reduction at depth 10 ranged from 13% to 16% across two screens. The one-ply warm-up starts a new game per position, so games provide the main test of history across moves.

### Matched games

All trials used 5+0.05, one thread, 128 MiB hash, Fast Root Search, no opening book after ply 16, reversed colors, six concurrent games, and logistic SPRT 0 versus +20 Elo with boundaries ±2.94. The reference label in the raw log is always Release. Each row is a separate test. The first two sets use unused external openings. Confirmation and the follow-up comparison use different positions from tree/fresh.pgn after excluding earlier positions by EPD.

| Candidate | Reference | Set | W / D / L | Score | LLR |
| --- | --- | --- | --- | --- | --- |
| M3 | M2 | set48 | 16 / 57 / 7 | 55.62% | +1.72 |
| M3 | ChecksNear | set88 | 24 / 54 / 2 | 63.75% | +2.24 |
| M3 | ChecksNear | fresh | 37 / 59 / 12 | 61.57% | +2.99 |

The independent fresh match crossed +2.94 after 54 completed pairs, favoring +20 over 0 at this clock. An extra unpaired game in the PGN is excluded from the match result. Both input checksums and paired scores were verified. This result is specific to one thread and 5+0.05. The comparison with M2 remains inconclusive.

### Reproduce M3

Use the main checkout's build directory as LABDATA. Keep all engine experiments sequential. The openings script excludes the positions already used in earlier milestones. Each match has a fresh output directory.

```sh
lab=experiments/nova
python3 "$lab/openings.py" "$LABDATA/rank" "$LABDATA/tree" books
export TC=5+0.05
ROUNDS=40 sh "$lab/match.sh" "$M2" "$M3" books/set48.pgn previous
ROUNDS=40 sh "$lab/match.sh" "$REF" "$M3" books/set88.pgn release
ROUNDS=80 sh "$lab/match.sh" "$REF" "$M3" books/fresh.pgn confirm
python3 "$lab/verify_match.py" confirm books/fresh.pgn
python3 "$lab/phases.py" previous/games.pgn release/games.pgn
```

The phase summary uses adjacent plies with numerical scores within two pawns for both sides. On set88 the median time per move in the first 15 full moves after book was 233 ms for both engines. Median depths were 12 for Nova and 13 for release. Later in the game both typically spent 50–125 ms per move.

### Faster search challenger

One challenger combined subtree-cost root sorting, 18/40 cp aspiration caps after depth four, tighter extension budgets and an additional reduction on late quiets with weak history behind a TT capture. The last 24 positions from the 48-position suite were excluded from development screening.

| Depth 10 | M2 | M3 | Challenger | Release |
| --- | ---: | ---: | ---: | ---: |
| Evaluator calls on development set | 2,089,777 | 1,888,281 | 1,354,999 | 1,110,814 |
| Move generations on development set | 1,075,862 | 1,031,219 | 714,434 | 700,664 |
| Total seconds on held-out set | 2.85 | 2.62 | 1.94 | 1.37 |
| Median time ratio to M2 on held-out set | 1 | 0.90 | 0.61 | 0.50 |

On 40 new opening pairs (challenge.pgn), the challenger scored 12 wins, 56 draws and 12 losses against M3, ending at −0.51 LLR. In competitive positions its median depth was 12 versus 11 for M3 in moves 24–53. Keep M3 as the default. Median speed and total time can tell different stories when a handful of searches are costly.

### Evaluation and build optimization

The optimized build (08b7aaeeb1dd) uses the same search as the SPRT winner (57bd1c6d1a32). It caches Stockfish's blended network value before rule-50 scaling, then reapplies the exact clock adjustment, clamp and conversion for every query. It uses 65,536 entries instead of 16,384, costing an extra 768 KiB per worker on arm64. The network weights are unchanged. The 159 passing tests include comparison with a fresh evaluation at halfmove clocks 0 through 100 for both sides.

On Apple Silicon, the larger pre-adjustment cache alone reduced paired median time to depth 10 by about 2% in two runs. Apple Clang instrumentation PGO with interprocedural optimization alone saved 5–6%. Together they reduced the median by 7.1% on 48 positions and by 6.8% on the 24 excluded from compiler training. All 48 moves, scores and individual node counts matched the SPRT winner (5,325,925 total nodes). Total time fell from 4.70 to 4.38 seconds. The match evidence applies to the original build. The optimized binary has only been checked for search parity and speed.

```sh
head -24 "$FENS" > training.fen
sh "$lab/pgo.sh" nova-pgo training.fen
optimized=nova-pgo/optimized/src/skaks
python3 "$lab/screen.py" "$FENS" parity.json "$M3" "$optimized"
python3 "$lab/parity.py" parity.json "$M3" "$optimized" 24
```

Use Apple Clang and xcrun. Additional CMake options after training.fen can provide local NNUE and dependency directories. Use a fresh build directory per profiling run.

## External checks and ranking

The optimized binary scored 34/21/9 W/D/L against Onyx 2.0 on the external set. Its 46/17/1 result against Sable 3.0.0 is unreliable. Sable forfeited three games on time and reported depth zero on 554 plies. The seven pairs with neither signal were 8/5/1. This is post-selection, so it cannot replace the original test. A serial rerun of both affected timeout pairs was 2/1/1 with no warnings of either type. Both original SPRTs ended at +1.79 without a decision.

The diagnostic tools found no rule-50-adjusted DTZ outcome drops on 2,067 moves in five-piece or smaller positions in the three M3 logs and the two external logs, including unpaired games. This screen does not model repetition history. A trial preserving finished root improvements during interrupted iterations changed four of 93 cold replays of 31 loss positions. It changed none at the original node budget. Stockfish 18 rated 24 of 31 replay choices within 20 cp of the best examined candidate at that budget for both variants. This does not support enabling the experiment. Replaying a FEN cold removes history, search state and the original clock.

### Ranking protocol

The ladder uses six independent logistic SPRTs against optimized Nova, comparing −15 to +15 Elo at 5% error settings per match, with a cap of 606 opening pairs. Unlike a promotion test, either direction can win. The first 32 pairs of each match give a common opening sample for a relative ranking anchored at Nova = 0. Opponents do not play one another. Ratings are local to the specified pool and clock. Do not equate any rating with Stockfish's limited-strength UCI setting. Overlapping ranges indicate uncertainty. No family-wise adjustment is applied.

Each game uses one thread, 128 MiB hash, 5 seconds and a 50 ms increment. Three comparisons run at a time with one game per comparison. Sable's Move Overhead is 10 ms, Onyx's book is off and Stockfish 18 uses UCI_LimitStrength with UCI_Elo at its maximum of 3190. The references are Nova M2, ChecksNear, the archived pre-NEON 0.20.10, Onyx 2.0 and Sable 3.0.0 in addition to limited Stockfish. The ranking is separate from previous matches.

Run from build/nova using the frozen local paths in ladder.sh. Python requires python-chess. Use a fresh directory for a new experiment. For an existing run, only refresh the standings after the watcher has exited.

```sh
lab=source/experiments/nova
PYTHON=python3 caffeinate -is sh "$lab/run_ladder.sh" new-directory
python3 "$lab/standings.py" new-directory
```

Open index.html in the output directory. Final verification checks both colors against the requested opening lines and reconciles the score with Fastchess. The audit flags games with unusual terminations or depth-zero reports. Each input checksum is rechecked at match completion.

## Selectivity trial

This candidate combines narrower aspiration windows and tighter extension budgets with capture ProbCut and reduced-depth quiet futility. In non-PV positions a promising capture must clear a raised threshold in quiescence and again in a reduced scout. A recent refuting TT bound blocks the attempt. Quiet futility uses the expected reduced search depth for late low-history moves. Checks, promotions and protected replies retain their existing quiet pruning exemptions.

All variants passed 159 tests. Matched Release builds without PGO used the same networks and clock-aware cache. The development set used the first 24 positions, followed by a separate check on the remaining 24. Time measurements ran at reduced process priority while the ladder was active and can be noisy.

| Depth 10 | M3 | Windows and reductions | Plus ProbCut | Plus quiet pruning |
| --- | ---: | ---: | ---: | ---: |
| Development nodes | 2,245,174 | 1,398,673 | 1,321,965 | 1,280,178 |
| Held-out nodes | 3,080,751 | — | 2,225,162 | 1,716,104 |
| Held-out total time | 2.74 s | — | 2.11 s | 1.64 s |

The final candidate changed nine of 24 held-out moves. In a separate match against M3, Nova Cut scored 13 wins, 54 draws and five losses (55.56%). The paired logistic SPRT crossed the upper boundary at +2.97 for −15 versus +15 Elo. Both engines used one thread and 128 MiB at 5+0.05 on reversed openings from m2/reverse.pgn.

## 0.24.0 release

The Apple Silicon PGO build passed 159 tests. It reproduced every move, score and node count across 48 depth-10 positions (2,996,282 nodes). Total elapsed time fell from 2.686 to 2.513 seconds compared with the same search without PGO. These timings describe one machine and position set.

Run from the lab directory. Set PYTHON to a Python interpreter with python-chess. Use a fresh output directory with a book.pgn containing at least 96 opening lines. The release used lines 101–196 from the original ladder book. Each engine plays both colors from the first 16 plies, at one thread and 128 MiB. On macOS, caffeinate holds sleep assertions for the lifetime of the command. Keep the computer plugged in and its lid open.

```sh
export NOVA_BINARY="$PWD/v024/skaks"
lab=source/experiments/nova
for opponent in Onyx Sable SF3190 Obsidian Reckless; do
  pairs=96
  case "$opponent" in Obsidian|Reckless) pairs=10 ;; esac
  ROUNDS=$pairs caffeinate -is sh "$lab/ladder.sh" field "$opponent"
done
"$PYTHON" "$lab/standings.py" field --release
caffeinate -is "$PYTHON" "$lab/turning_points.py" "$(command -v stockfish)" points.json field/Obsidian/games.pgn field/Reckless/games.pgn
"$PYTHON" "$lab/ponder_smoke.py" "$NOVA_BINARY"
```

The loss screen tests up to three candidate moves per loss selected by disagreement or a drop in Skaks’ own evaluation. Stockfish compares the best line to a search restricted to the played move at 120k nodes each, repeating gaps of at least 45 centipawns at 600k. This is a way to find positions for experiments. Different search trees and missing repetition history can change the estimates.

### Field results

Skaks 0.24.0 played at 5+0.05. The three release matches used the logistic −15/+15 Elo test with 5% error settings. The two shorter matches stopped at ten pairs each. None of the games had a time loss or depth-zero report. The rating limit on Stockfish is a UCI setting. These matches do not establish an absolute Elo.

| Opponent | W / D / L | Score | LLR | Decision |
| --- | ---: | ---: | ---: | --- |
| Onyx 2.0 | 47 / 22 / 1 | 82.86% | 3.02 | Nova ahead |
| Sable 3.0 | 35 / 33 / 2 | 73.57% | 3.02 | Nova ahead |
| Stockfish 18 limited to 3190 | 39 / 25 / 6 | 73.57% | 3.02 | Nova ahead |
| Obsidian dev-16.15 | 0 / 9 / 11 | 22.50% | -0.86 | Inconclusive |
| Reckless 0.9.0 | 0 / 8 / 12 | 20.00% | -0.86 | Inconclusive |

### Learning from losses

Of 69 decisions screened against Obsidian and Reckless, nine cleared the initial verification threshold. Stockfish 18 still preferred the alternative by at least 45 centipawns in eight cases after searching each of the two moves separately for three million nodes. The resulting [positions](decisions.json) store scores from the player's perspective. These are comparison lines, not proven solutions. Replay with a cold hash at the game node count and at four times that budget.

```sh
"$PYTHON" "$lab/replay_decisions.py" "$NOVA_BINARY" "$lab/decisions.json"
```

Skaks found 37.Kc4 against Obsidian and 56...Rf8 against Reckless at the larger budget. Disabling late move reductions in pawn endings found Kc4 sooner, but across 21 other pawn endings played with both colors at 1+0.05 the change scored 12 wins, 17 draws and 13 losses. Disabling root reductions found 26.Ne4 against Obsidian at the original budget and scored 17 wins, 33 draws and 14 losses on a separate 32-pair screen at 1+0.01. Neither result justifies changing the release settings.
