# When should Skaks trust a cached move?

The [ordering experiment](README.md) found its biggest node saving when deeper hints replaced a preferred move. This follow-up tests decisions that Skaks can make during play. It restricts the experiment to actual transposition table (TT) hits at internal non-PV nodes, outside check and restricted searches, with at least two plies left. The code keeps the normal TT score cutoffs. A demoted move goes through the ordinary picker and loses TT-specific search treatment, including protection from some pruning. This tests that combined change.

## Reliability

The audit records whether a completed search produced a beta cutoff from the cached move, another move, or neither. Upper and lower bounds are oriented to the side to move. The percentages below condition on a cutoff occurring. They do not measure how often a move is best when the search fails low.

| Cached entry | First 96 openings, depth 7 | Next 96 openings, depth 8 |
| --- | ---: | ---: |
| Exact | 444 / 478 (92.9%) | 684 / 737 (92.8%) |
| Lower bound | 83,802 / 84,901 (98.7%) | 149,733 / 152,258 (98.3%) |
| Upper bound | 1,067 / 2,018 (52.9%) | 2,254 / 4,539 (49.7%) |
| Upper bound below beta, capture or promotion | 161 / 622 (25.9%) | 404 / 1,548 (26.1%) |

The final row is a subset of the upper-bound row. In the second set, 14,439 of 15,987 searches in that subset had no cutoff at all. A move can still help establish a bound or avoid expensive alternatives in those searches.

## Screening

The first 240 distinct layouts after 16 plies of 8moves_v3 supplied training examples. The next 128 layouts were reserved for the earlier experiments and skipped here. Layouts 369–464 were used to screen variants. The reference is the release two plies deeper. Negative node changes indicate less work. Intervals use 5,000 paired opening bootstrap samples.

| Move returned to normal ordering | Node change | 95% interval | Changed moves | Reference matches / 96 |
| --- | ---: | ---: | ---: | ---: |
| None (release) | — | — | 0 | 79 |
| Any upper bound | +0.83% | −2.54 to +4.36% | 20 | 68 |
| Upper bound, quiet with nonpositive history | +0.21% | −2.90 to +3.20% | 18 | 66 |
| Upper bound, cached depth at least two plies short | −0.15% | −4.66 to +3.66% | 14 | 68 |
| Quiet, below beta and at least two plies short | +1.86% | −0.63 to +4.51% | 6 | 77 |
| Learned rule | −1.50% | −3.85 to +0.75% | 13 | 74 |

The learned rule groups moves by bound, move type, history sign, depth gap, score relative to beta and expected cutoff. A group needs at least 64 cutoffs, with other moves outnumbering cached cutoffs by more than the square root of the total. The selected groups (98, 99, 102, 103) reduce to a single condition, a capture or promotion with an upper bound below beta. The [standalone patch](tactical.patch) implements this condition without loading data files.

On layouts 465–560 at depth 8, the rule used 6,664,537 nodes against 6,701,973 for the release (−0.56%, paired interval −3.76% to +2.82%). It changed 24 choices. Agreement with the depth-10 release fell from 76 to 58. The audit matched the release on every move and node count across both sets. The standalone build likewise matched the learned rule on all 192 searches.

## Reproduce

Use the [lab prerequisites](README.md#reproduce) and a fresh output directory for each match. Run from the repository root with Stockfish 18 and Fastchess on PATH.

```sh
lab=experiments/search_lab
book=/path/to/8moves_v3.pgn
python3 "$lab/build.py" tt
python3 "$lab/tt.py" screen "$book"
python3 "$lab/tt.py" learned
python3 "$lab/build.py" tactical
python3 "$lab/tt.py" verify
python3 "$lab/tt.py" book "$book"
bash "$lab/tt_match.sh" build/ttstudy/fresh.pgn
python3 "$lab/tt.py" judge "$(command -v stockfish)"
```

Generated files stay in `build/ttstudy`. The match book takes the next 512 distinct layouts, excluding the previous 560. The match uses one thread and 32 MiB hash per engine, 0.5 s plus 5 ms, 100 ms timeout allowance, four games concurrently, 16 book plies and both colors. The logistic SPRT compares 0 and +20 Elo at 5% error rates, with a cap of 128 pairs and seed 394705.

## Match and independent evaluation

**Keep the release behavior.** The standalone rule scored 64 wins, 91 losses and 87 draws (44.42%). Fastchess crossed the lower boundary at 242 games with LLR −2.96, rejecting the proposed +20 Elo improvement. Its estimate was −38.93 ±34.42 Elo at this time control. The PGN contained 121 complete color-reversed pairs, all outside the 560 layouts used earlier. No time forfeits were reported.

Stockfish 18 independently searched each proposed reply position for 150,000 nodes with a fresh game, one thread and 32 MiB hash. Scores are from the original player's perspective. In the 13 screening disagreements the candidate scored higher five times and lower eight times (mean difference −2.1 cp). In the 24 confirmation disagreements it scored higher 12 times and lower 12 times (mean difference −8.2 cp). Small score differences are noisy.

The classifier correctly identified a group with low first-move cutoff share. It did not estimate the cost of searching that move first versus delaying it, especially when no move causes a cutoff. Future tests should measure that cost directly and separate move ordering from pruning exemptions.
