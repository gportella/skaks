# Correction history and move ordering

## Decision

Keep persistent correction history with smaller updates and a filter on training positions. The filtered build passed a 0 versus +20 Elo SPRT against unrestricted persistence. Its match against the earlier per-search reset reached the game cap without a decision. The result supports replacing unrestricted persistence. A gain over resetting remains unproven.

The update uses one quarter of the old multiplier before clamping. Only quiet best moves outside check can teach corrections, and mate scores are excluded. For example, a lower bound of +20 gives no reason to lower a static estimate of +30. A lower bound of +40 does establish that +30 was too low. The test measures filtering and scaling together. The release factors out the bound check for unit testing. It reproduced the trial's moves, scores, nodes, depths and PVs across 160 searches in eight game sequences.

## Games

Fastchess ran one thread and 32 MiB hash per engine at 12,000 nodes per move with four concurrent games per match. Opening pairs reverse colors after the same 16 book plies. Screens used 50 pairs from the drive study. Confirmations used the separate budget confirmation book, a 300-pair limit, logistic hypotheses 0 and +20 Elo, and 5% error probabilities. Each match in a phase used the same opening seed. Some matches ran concurrently. These measure fixed-node strength. There is no clock-speed or external rating estimate here.

| Screen | Opponent | W / D / L | Score |
| --- | --- | ---: | ---: |
| Retain one quarter between searches | Reset | 25 / 49 / 26 | 49.50% |
| Filter and scale | Reset | 32 / 37 / 31 | 50.50% |
| Add capture history | Filter and scale | 27 / 40 / 33 | 47.00% |
| Add threat ordering | Filter and scale | 35 / 43 / 22 | 56.50% |

| Confirmation | Opponent | W / D / L | Score | LLR | Decision |
| --- | --- | ---: | ---: | ---: | --- |
| Filter and scale | Unrestricted persistence | 120 / 95 / 77 | 57.36% | +3.02 | Upper boundary |
| Filter and scale | Reset | 201 / 213 / 186 | 51.25% | −0.21 | Inconclusive |
| Add threat ordering | Filter and scale | 83 / 83 / 98 | 47.16% | −3.04 | Lower boundary |
| Add threat ordering | Reset | 194 / 221 / 185 | 50.75% | −0.90 | Inconclusive |

The capture trial uses signed updates by moving piece, destination and victim type. It samples the bonus before deferred SEE and retains it when resolving captures. The threat trial rewards minor pieces leaving pawn attacks and major pieces escaping pawn or knight attacks. Entering those attacks receives the opposite adjustment. Neither changed pruning directly. Both remain isolated experiments. The threat screen reversed on confirmation against the same filtered control. Only complete pairs enter the table, including when a stopped match leaves a single game in its PGN.

## Transposition table pressure

The serial instrumented build replayed 369 White turns from eight games, retaining the table between turns and clearing it on a new game. A blocked new key means every slot was deeper. Rejections for a previously stored key are counted separately.

| Hash | Nodes per move | Attempted stores | Deeper same key | New key blocked | New key evicted an entry |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 32 MiB | 12,000 | 2,023,996 | 55,944 | 0 | 211 |
| 1 MiB | 12,000 | 2,050,514 | 52,898 | 66,134 | 992,167 |
| 32 MiB | 60,000 | 10,359,421 | 339,025 | 1,271 | 325,718 |

The short 32 MiB matches rarely exercise replacement. For an aging trial, use a smaller hash or longer search first, then confirm at the intended playing settings. These counts do not measure the strength of any age policy.

## Reproduction

Start with a fresh build/signals directory, a Ninja release, python-chess, Fastchess and the opening files from the drive and budget studies. Use the trial binaries only in single-thread runs. The reset reference for the original matches was saved before enabling persistence. The reset patch reconstructs its per-search behavior for the one-thread setting. The pressure counters assume serial execution.

```sh
cmake --build build/release --target skaks chess_engine_tests
for v in persist reset decay filter capture threat pressure; do
  python3 experiments/signals/build.py "$v"
done
sh experiments/signals/play.sh decay reset screen
sh experiments/signals/play.sh filter reset screen
sh experiments/signals/play.sh capture filter screen
sh experiments/signals/play.sh threat filter screen
sh experiments/signals/play.sh filter persist confirm
sh experiments/signals/play.sh filter reset confirm
sh experiments/signals/play.sh threat filter confirm
sh experiments/signals/play.sh threat reset confirm
python3 experiments/signals/report.py
python3 experiments/signals/pressure.py
python3 experiments/signals/verify.py filter
```
