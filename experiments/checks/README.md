# Check detection at search leaves

The baseline rejects impossible direct and discovered checks geometrically, then makes and undoes the remaining candidate moves. The [trial](bitboards.patch) computes the occupancy after the move, updates the relevant slider sets and tests rays from the defending king. It handles promotions, both castles and en passant without mutating the board. It computes this on demand. A per-node cache of check squares remains untested.

With the [counters](count.patch) applied separately to the baseline, the 20 opening exits in the [speed benchmark](../speed/bench.py) reached depth eight in 1,361,598 nodes. Excluding warmup, 127,848 check queries led to 72,135 make/undo pairs and 14,144 checks. The default quiet-check limit was zero.

The [paired benchmark](../speed/paired.py) ran the trial and current release on the same 40 opening exits four times each, one thread and 32 MiB hash. All 160 pairs agreed on the final move and iteration scores, nodes, selective depths and principal variations. Both builds passed 142 tests with KQvK enabled.

| Depth | Median paired time change | 95% bootstrap interval by position |
| ---: | ---: | ---: |
| 3 | +0.23% | −1.08% to +1.60% |
| 5 | +1.04% | +0.23% to +1.95% |
| 8 | +0.81% | +0.34% to +1.21% |

Positive changes mean slower searches. Keep the existing implementation. These timings cover one Apple Silicon release build and include UCI latency. No match or Elo estimate was needed for this speed comparison.

For reproduction, use a clean experimental copy of the current source for each patch. Apply one patch with `patch include/chess/search_detail.hpp < experiments/checks/bitboards.patch` or substitute `count.patch`. Build each with the same Ninja release settings. Use a fresh directory in place of build/speed in the speed scripts, with the original executable named base, the bitboard executable named trial and the counter executable named hits. Run paired.py final trial 4 and bench.py instrument 1 hits. Discard the first counter line for the warmup. The paired section of report.py computes the time savings, whose signs are inverted above.
