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

## Late move reductions on Skaks 0.22.0

Run from the repository root with Fastchess on PATH and python-chess and PyYAML installed.
Supply 16-ply opening PGNs in `build/drive/game-book.pgn` and
`build/budget/confirm.pgn` with at least 384 and 300 distinct positions respectively.
The tuner rejects overlapping final positions. Pick a fresh output directory for each run.

```sh
PYTHONPATH=. python3 -B experiments/signals/tune_lmr.py build/lmr-022 --engine build/ponder/skaks-release/src/skaks
python3 -B experiments/signals/report.py --lmr build/lmr-022
```

Each of 32 SPSA steps plays opposite perturbations on 12 new openings in both
colors at 12,000 nodes per move. The four search parameters control the LMR
intercept, divisor, PV offset and history divisor. The binary stays fixed.
`steps.jsonl` records both vectors, game results and the updated center.
Training scores compare different opponents at each step and cannot measure
a gain over the release.

The average center of steps 17–32 becomes `candidate.yaml`. Only this candidate
plays against the unchanged binary defaults on the separate confirmation book.
The logistic SPRT tests 0 against +20 Elo with 5% errors and a 300-pair limit.
A run reaching the cap between the boundaries is inconclusive. The report
checks color reversal, unique lines and the final totals against the PGNs.
The tuner leaves installed engines and their configuration untouched.

### Run lmr-022

The 768 tuning games produced this experimental vector with release SHA-256
`3e17c2fba79271819fb046cbb3e00e6b20dc5f9fbce7dd91cd2eb555cf4e6cd0`.

| Parameter | Release | Candidate |
|---|---:|---:|
| lmr_intercept | 1 | 0.9929 |
| lmr_divisor | 1.5 | 1.5185 |
| lmr_pv_offset | 1 | 1.029 |
| lmr_history_divisor | 8000 | 7962.3382 |

The candidate scored 189 wins, 188 draws and 183 losses (50.54%) in 280
held-out pairs. Fastchess estimated +3.72 ± 11.91 Elo. LLR reached −3.15
against the −2.94 boundary, favoring 0 over +20 Elo. Keep the release defaults.
This small fixed-node test leaves smaller gains or losses unresolved.

## Pruning and aspiration windows on Skaks 0.22.0

```sh
PYTHONPATH=. python3 -B experiments/signals/tune_pruning.py build/pruning-022
python3 -B experiments/signals/report.py --pruning build/pruning-022
```

This experiment uses the same books, 12,000 nodes per move, one thread and
32 MB of hash per engine as the LMR run. Six profiles play the release on
the same 60 pairs. The highest scoring profile above 50% advances, with
ties favoring fewer changes. Only that profile gets the 0 versus +20 Elo
SPRT on separate openings. Both stages apply the options via UCI.
The original 0.22.0 YAML loader ignored SEE, ProbCut, razor and futility
settings. Use the rebuilt loader for YAML profiles containing those keys.

| Profile | Change from default | W / D / L | Score |
|---|---|---:|---:|
| delta | Quiescence delta margin 250 → 125 | 47 / 42 / 31 | 56.67% |
| equal | Capture SEE threshold 10 → 0 | 44 / 39 / 37 | 52.92% |
| balanced | delta + equal + window | 42 / 42 / 36 | 52.50% |
| pressure | delta + selective + window | 48 / 29 / 43 | 52.08% |
| selective | Razor bonus 80 → 35 and ProbCut margin 250 → 150 | 40 / 38 / 42 | 49.17% |
| window | Initial aspiration window 100 → 50 | 39 / 37 / 44 | 47.92% |

The delta profile scored 198 wins, 209 draws and 193 losses on the 300
confirmation pairs (50.42%, +2.90 ± 17.04 Elo). The LLR of −1.86 stayed
between ±2.94 at the cap. The test was inconclusive. Keep the 250 default.
