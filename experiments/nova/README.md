# Skaks Nova — first search milestone

This research branch starts at 45b9730. Nova replaces the recursive negamax and move evaluation paths with templated PV and scout search, integer bounds, worker-local PV buffers, history updates on quiet cutoffs, internal reductions, late move reductions and full-depth verification. Quiescence owns the horizon node. A flat depth-one search from the initial position counts 21 nodes.

Nova retains the existing UCI driver, iterative deepening and aspiration loop, staged picker, NNUE, correction history, Syzygy probes, transposition table and Lazy SMP workers. It omits several release features including singular extensions and ProbCut. It does not import the separately generated ChecksNear ranking policy. The comparison measures the combined effect of this design. It does not isolate a particular heuristic. TT aging and shared static evaluations were deferred.

## Comparison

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
