# Where does better ordering help Skaks?

These are single-thread experiments on top of `1b1751e`. They build a separate binary in `build/lab`. The shipped engine, its weights and its defaults stay untouched.

## Reproduce

Start with the configured Ninja Release build used for this checkout, including its Stockfish 18 networks. The build script reuses the compile and link commands for the static core library. It requires Ninja, a POSIX patch utility and Python with python-chess, NumPy and PyTorch. The timed check also expects the matching release at `build/skaks`.

```sh
cmake --build build/release --target skaks
lab=experiments/search_lab
python3 "$lab/build.py"
python3 "$lab/run.py" data /path/to/8moves_v3.pgn
python3 "$lab/train.py"
python3 "$lab/run.py" base oracle internal cached missing quiet policy risk unstable
python3 "$lab/report.py"
python3 "$lab/timed.py"
```

The runner uses no opening book during search, one thread and 16 MiB hash. Each position starts a new UCI game. It takes the first 368 distinct board layouts after 16 plies, preserving move history. Training uses 240 openings, validation uses 48 and the final comparison uses 80. The split separates starting layouts. Related openings and transpositions can still occur across splits.

The control searches to depth 7. A separate depth-10 Skaks run provides a reference move per position. Agreement measures consistency with deeper Skaks analysis. It cannot establish objective move quality or playing strength. Node intervals resample complete positions 5,000 times. They describe this opening sample and are exploratory across multiple variants.

## How the tests work

- **Oracle** records moves that raised alpha at depth 3 or greater in the reference run. For each position key it keeps the deepest such move, taking the last on ties. The replay promotes that move if legal. The hint may be a cutoff move, and even the deepest recorded hint can come from a shallow subtree. Hint production costs are excluded. This is a diagnostic with privileged information.
- **Internal** excludes the root. **Cached** and **missing** restrict internal hints to nodes with and without a legal transposition table move, respectively. Their effects can interact because each changes the subsequent tree.
- **Quiet** promotes a hinted quiet move into the first quiet slot among the first eight moves at non-check nodes without a cached move, excluding the root. **Policy** uses the same slots with a 12-input, eight-hidden-unit ReLU network. Labels are the search's own alpha-raising moves on the training openings at 60,000 nodes per opening. Rank, piece type, destination centrality and search context are available. History is masked because logging follows history updates.
- **Risk** audits every fifth eligible reduced scout that fails to raise alpha. It rechecks at full depth and records whether the score crosses alpha. Rechecks affect the data collection tree. A second small classifier ranks moves by this risk. During replay it reduces the reduction by one ply above the training set's 90th percentile. The replay applies that rule before the scout, so it sees a wider population than the audited failures.
- **Unstable** reduces the reduction by one ply when consecutive available static evaluations differ by at least 100 centipawns after adjusting for side to move. This is a simple proxy for uncertainty.
- **Tiny NNUE** fits a material scale and learns a residual with a 32-unit additive piece-square accumulator, turn feature and ReLU readout. The target is Skaks's existing Stockfish 18 static score, from White's perspective. The trainer excludes extreme scores, deduplicates inputs, removes exact training overlaps from validation and checks 256 incremental updates against full refreshes. The checkpoint stays offline in `build/lab/tiny.pt`.

`timed.py` first compares the unmodified release to the lab control at depth 7, then rotates the order of the four playable lab modes on the same positions at 50 ms each. Each search runs alone. Timing results can vary with CPU scheduling.

## Results on 2026-12-24

The control matched the release on all 80 best moves, depths and node counts. Positive node changes mean more work. The last column counts matches to the depth-10 move.

| Depth-7 mode | Total nodes | Change | Paired 95% interval for change | Matches / 80 |
| --- | ---: | ---: | ---: | ---: |
| Control | 3,346,760 | — | — | 48 |
| Oracle | 3,187,185 | −4.77% | −8.1% to −1.5% | 54 |
| Internal | 3,068,437 | −8.32% | −11.7% to −4.8% | 52 |
| Cached | 3,032,416 | −9.39% | −12.8% to −5.8% | 51 |
| Missing | 3,279,438 | −2.01% | −4.5% to +0.1% | 44 |
| Quiet | 3,356,400 | +0.29% | −1.7% to +2.6% | 42 |
| Policy | 3,348,852 | +0.06% | 0.0% to +0.2% | 48 |
| Risk | 3,625,785 | +8.34% | +3.3% to +13.8% | 45 |
| Unstable | 3,352,658 | +0.18% | −1.0% to +1.4% | 47 |

The strongest node reduction came from changing the first move at internal nodes where Skaks already had a preferred move. The picker can receive that move from the transposition table or internal iterative deepening. The cached variant gained ten reference matches and lost seven. Reordering also changes pruning and reductions, so fewer nodes alone cannot establish equal-quality search. The next test should distinguish weak upper-bound entries from exact and lower-bound entries before overriding any move in ordinary play.

The policy trained on 92,970 candidates and changed zero root choices. The risk model trained on 260,289 rechecks. On validation, 168 of 50,304 rechecks reversed the scout verdict. The highest-risk group contained 64 of those misses in 5,038 examples. Protecting this group unconditionally cost extra nodes.

The evaluator trained on 238,320 unique inputs. On 47,506 validation inputs, mean absolute error against the existing static evaluator fell from 121.9 centipawns for fitted material to 77.7 for material plus the network. The existing evaluator is the teacher here. No playing-strength comparison was made for this checkpoint.

With a 50 ms UCI move budget the control matched 45 of 80 depth-10 moves, policy 44, risk 44 and unstable 47. All four reported 38 ms median search time. The small differences in this single timed pass do not justify promoting a variant.

The [cached move follow-up](TT.md) tested five rules and rejected the selected candidate after 242 paired-match games.
