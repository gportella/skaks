# Skaks chess engine

![Colourful Skaks chess banner](assets/images/skaks_pict.png)

Skaks is a C++23 chess engine I build for fun and to learn how chess search works. I use Stockfish 18’s NNUE evaluator so I can spend more time on the parts I enjoy most — deciding which moves to search, how deeply to search them and when to stop.

Skaks speaks UCI and works in chess GUIs such as En Croissant. It also supports self-play, position analysis and performance experiments.

[Build and play](#build-and-play) · [Search methods](#search-methods) · [Versions](#versions) · [Results](#results) · [Testing](#testing) · [Parallel search](#parallel-search)

## Build and play

Use CMake 3.24 or newer, Ninja, Git and Clang with C++23 support. The first build needs internet access to fetch missing dependencies and NNUE networks.

```sh
cmake --preset dev-release
cmake --build --preset dev-release
build/release/src/skaks --version
build/release/src/skaks --uci
```

Add `build/release/src/skaks` as a local UCI engine in your GUI. Running Skaks without arguments also starts UCI. When passing options such as `--threads 4`, include `--uci` explicitly to avoid starting self-play. For a quick manual check, send these commands in order, waiting for `uciok` and `readyok` before continuing.

```text
uci
setoption name Threads value 4
setoption name Hash value 128
isready
position startpos moves e2e4 c7c5
go depth 10
```

Look for `bestmove` after the search. Send `quit` to exit. Use `--help` for CLI options or `-vv` for build details.

| Setting | What it controls |
| --- | --- |
| `Threads` | Search threads, including the coordinator. Use one thread for repeatable comparisons. Fixed-node searches always use one thread. |
| `Hash` | Transposition table size in MiB. |
| `Ponder` | Search during the opponent’s turn when the GUI sends `go ponder`. The turn clock starts on `ponderhit`. |
| `Fast Root Search` | Experimental, off by default. Spend less time on forced replies in clocked games. See [Nova measurements](experiments/nova/README.md). |
| `SyzygyPath` | Directory containing local endgame tablebases. On startup, Skaks uses `SKAKS_SYZYGY_PATH` or automatically discovers the pair of directories `~/.local/share/skaks/Syzygy345WDL` and `~/.local/share/skaks/Syzygy345DTZ`. |
| `--no-polyglot` | Disable opening book moves when benchmarking search. Use `--polyglot-book PATH` to select a book. |

UCI file logging is off by default. Set `SKAKS_UCI_LOG` to a writable file path before starting Skaks to append protocol messages for debugging.

To install the release binary under `~/bin`, run `cmake --install build/release --prefix "$HOME"`. For a debug build with sanitizers, use the `dev-debug` configure and build presets.

![Chess artwork](assets/images/strip_top.png)

## Search methods

| Stage | How Skaks handles it |
| --- | --- |
| Move generation | Bitboards, precomputed attacks and magic bitboards for sliding pieces. A legal transposition move can be tried before generating the remaining moves. |
| Search | Iterative deepening, negamax alpha-beta, principal variation search and aspiration windows. A move that beats a reduced search window gets a closer look. |
| Move ordering | Try the cached move first. Rank captures by victim, attacker and static exchange evaluation (SEE). Even exchanges rank ahead of ordinary quiet moves. Killers, countermoves and history tables guide quiet moves. |
| Selectivity | Nova reduces late quiet moves and verifies improvements at full depth. ProbCut checks promising captures in quiescence and a reduced search before pruning. Shallow reverse futility and null-move reductions use the change in static evaluation. Quiescence checks forcing captures before discarding losing exchanges. Mate-distance pruning cuts lines that cannot improve the result. |
| Evaluation | Incremental Stockfish 18 NNUE updates through the Skaks adapter. The adapter converts evaluation units to centipawns. Workers retain evaluation corrections and age move histories across searches. They learn from quiet best moves outside check when the score or bound establishes the direction of the error. A new game clears the corrections. |
| Draws and endings | Repetition history, insufficient material, the fifty-move rule and optional Syzygy probes. A checkmating move takes precedence over a draw claim. |
| Clock management | Soft and hard deadlines account for time remaining and increment. Stable best moves can finish early. A falling score or changing principal variation can justify another iteration. In sudden death with no increment, Skaks budgets for 30 more moves at 60 seconds or less and 40 at five seconds or less. An explicit `movestogo` takes precedence. |

The UCI `seldepth` value tracks the deepest ply reached across iterations, retries, quiescence and collected helper results. Skaks searches at least one move before using static exchange evaluation to prune captures. Late quiet pruning considers history and the depth the move would receive after reductions. The [Nova experiments](experiments/nova/README.md) document the search and paired tests. See also the [search experiments](experiments/drive/README.md), [depth study against Sable](experiments/budget/README.md) and [position suite](validation_puzzles/engine_lab/README.md).

### Evaluation choices

I tried tuning the handcrafted evaluation with piece-square tables, Texel fitting and self-play. Fitting game results better didn’t consistently translate into better play. In an early 954-game Fastchess comparison at 5 seconds plus 100 ms per move, the NNUE build scored 739 wins, 181 losses and 34 draws against the handcrafted build. That result motivated the switch to NNUE.

The Stockfish 18 adapter caches the blended network score before applying the halfmove clock adjustment. Every hit uses the current clock. Each adapter holds 262,144 full-key entries in 2 MiB. See the [speed measurements](experiments/speed/README.md) for earlier benchmarks.

CMake checks the two network files in `sf_nnue/` and downloads missing files into the build directory. Set `-Dnnue_dir=/path/to/networks` to supply them locally. Supported AArch64 builds enable NEON by default. To experiment with the handcrafted evaluator, configure with `-DSKAKS_ENABLE_HCE=ON` and run with `--no-nnue --uci`.

## Versions

The engine reports **0.25.0**. Use `git rev-parse --short HEAD` alongside the engine version when recording benchmarks.

| Version | Changes |
| --- | --- |
| 0.25.0 | Nova with negative extensions, capture-bound pruning, discounted reverse futility scores, faster check and exchange detection, and a packed NNUE cache. The Stockfish 18 weights are unchanged. |
| 0.24.0 | [Nova Cut](experiments/nova/README.md) with verified capture ProbCut, adaptive aspiration windows, persistent move ordering and a clock-aware NNUE cache. |
| 0.23.1 | [Optional Fast Root search](experiments/depth/README.md), sudden-death clock fixes, [Apple silicon NNUE speedup and repeatable benchmarks](experiments/cpuprofile/README.md). |
| 0.23.0 | Independent-root Lazy SMP, shared transposition bounds, quiescence probe reuse, tuning parameter fixes and an optional [profile-guided build](experiments/profile/README.md). |
| 0.22.0 | Negamax, staged move generation, cached NNUE scores, filtered correction history, revised reductions and time management, reusable search workers, selective depth reporting and clock-aware Syzygy root probing. |
| [0.21.1](https://github.com/gportella/skaks/commit/92aa81ef802fbd4eb420345f66322d07887a2e2b) | Protected root searches and quiescence fixes. |
| [0.21.0](https://github.com/gportella/skaks/commit/a8713270ed8964e1cb8430c2d84775342a74aecb) | Stockfish 18 NNUE and UCI pondering. |
| [0.20.12-clock](https://github.com/gportella/skaks/commit/8d3a3243ab013de11bc7108ca86091787799398f) | Fixed deadlines and time allocation between completed depths. |
| [0.20.11](https://github.com/gportella/skaks/commit/9c194276a5249e78560bf2791d18fb0cb6e04618) | Earlier search and NNUE improvements. |

![Chess artwork](assets/images/strip_mid.png)

## Results

These are local Fastchess comparisons. Each opening was played twice with reversed colors. The sequential probability ratio tests (SPRTs) compare 0 against +20 logistic Elo unless otherwise specified, with 5% error settings. The decision boundaries were ±2.94. A positive score at the game cap can still be inconclusive.

### Skaks 0.23.0

| Opponent | Threads | Wins | Draws | Losses | Score | LLR | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Skaks 0.20.12, local Ponder build | 8 | 100 | 6 | 0 | 97.17% | +2.96 | Passed |
| Skaks 0.22.0 | 8 | 57 | 47 | 16 | 67.08% | +2.95 | Passed |
| Sable 3.0.0 | 8 | 105 | 1 | 0 | 99.53% | +2.96 | Passed with clock caveat |
| Sable 3.0.0 | 1 | 34 | 54 | 40 | 47.66% | −0.91 | Inconclusive |

The eight-thread games used 0.5 seconds plus 5 ms per move and 128 MiB of hash per side. Sable reported zero depth and zero nodes on 34.5% of its recorded replies, which limits the result to this setup. With one thread, 32 MiB hash and 1 second plus 10 ms, that happened once in 10,999 replies. The [release gauntlet](experiments/profile/README.md#0230-release-gauntlet) includes the method and opening-pair results.

### Earlier experiments

| Change against its baseline | Threads | Wins | Losses | Draws | Score | LLR | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Earlier equal captures and stronger reductions | 1 | 127 | 83 | 108 | 56.9% | +3.00 | Passed |
| Bullet horizon of 20 moves instead of 12 | 1 | 90 | 48 | 56 | 60.8% | +2.98 | Passed |
| Reuse workers across searches | 8 | 96 | 77 | 83 | 53.7% | +1.55 | Inconclusive |

All three used 0.5 seconds plus 5 ms per move. The first two used 16 MiB hash per engine, the worker test 128 MiB. The worker test included one time loss by the previous build. Removing that opening pair gives 53.5%. The baselines differ, so these results cannot be added together.

At 2 seconds plus 20 ms per move, [the clock update](https://github.com/gportella/skaks/commit/44038e6faef5c5e7ef147f59550fd63957ae55a8) scored 56% against Stockfish 18 limited to 2950 and 49% against the 3000 setting. Each match lasted 50 games. These settings describe the opponent on this machine. Skaks has no established absolute rating from these tests.

## Testing

```sh
ctest --preset dev-release
python3 -m pip install python-chess
python3 scripts/compare_root_search.py build/release/src/skaks --variant tactical --nodes 20000 > build/paired.csv
```

The C++ tests cover move generation, board restoration, evaluation, search, clocks and UCI. The comparison script uses one thread and 16 MiB hash. It scores the reply after the setup move in the default puzzle CSV. Use `--depth 10` or `--ms 150` for other budgets. For an EPD suite, try `--suite validation_puzzles/eigennmann_rapid_engine.epd` or the [nine positions from Stockfish losses](validation_puzzles/regressions/README.md).

### Root search experiments

Apart from `SKAKS_ROOT_LMR`, these switches default to off. Ordering experiments apply to single-PV root searches without exclusions. From depth three, they keep the hash move first and can prioritize checks and promotions before ranking quiet moves by earlier search effort.

| Switch | Experiment |
| --- | --- |
| `SKAKS_ROOT_ORDER=1` | Search quiet moves that consumed more nodes in the previous iteration earlier. |
| `SKAKS_PRIORITIZE_CHECKS=1` | With root ordering enabled, prioritize checks and promotions. |
| `SKAKS_PROTECT_FORCING_CAPTURES=1` | Spare checking captures and capture promotions from main-search SEE pruning. Quiescence keeps its own filters. |
| `SKAKS_ROOT_LMR=1` | On by default; set to `0` to disable. Reduce late quiet root challengers and repeat at full depth if they raise alpha. |
| `SKAKS_CUTOFF_HISTORY=1` | Reward quiet cutoffs and penalize earlier failed quiet moves. |

The script’s `base` variant disables these switches. Choose `order`, `lmr` or `both` for quiet ordering and root reductions. Use `checks` for ordering with checks, `tactical` to add capture protection, or `forcing` to add root reductions. Compare `forcing` with `forcing-history` to isolate cutoff history. Compare `forcing-history` with `pv` to raise the interior PV reduction offset from 1.0 to 1.5.

### Python tooling

The [Python bindings](bindings/python/README.md) expose evaluation and search through `skaks_eval`. To install the bindings and the tuning CLI from the repository root, run the following in a Python environment.

```sh
python3 -m pip install -e ./bindings/python
python3 -m pip install -e .
skaks-opt perf-pgn --help
```

For local profiling, run `skaks --perf --perf-suite bench --depth 12 --threads 1 --no-polyglot`.
Each iteration clears the transposition table and correction history by default.
Add `--perf-warm-history` to retain learned corrections across iterations and
positions as in earlier versions. The NNUE score cache can stay warm in both
modes. Use `--perf-suite-file positions.fen` for a larger suite with one FEN
per line. Compare changes in paired games before drawing conclusions about strength.

![Knight](assets/images/knight.png)

## Search parameter tuning

Start with [search.cpp](src/search.cpp). `search_position` drives iterative deepening, `Nova::search_depth` searches the requested root lines and `Nova::search` explores the tree. [AspirationWindow](include/chess/aspiration_window.hpp) handles retries when a score falls outside the current window.

Nova reads aspiration and quiescence settings from [SearchParams](include/chess/search_params.hpp). Its pruning, reductions and extensions use [search_policy.hpp](include/chess/search_policy.hpp). Older UCI and YAML fields for those heuristics remain available for compatibility. Changing them does not tune Nova.

The Python tuner uses the release NNUE search defaults. The first Optuna trial evaluates that baseline. Select the executable explicitly when comparing versions, since a different Skaks binary may already be on your path.

```sh
python3 -m skaks_opt optimize-search --engine build/release/src/skaks \
  --search-nnue --seed 42 --trials 10 --depth 6 --output build/search-trial.yaml
```

This command measures search cost. Validate candidate settings in paired games before using them for play. The [SPSA pilot](experiments/signals/lmr_pilot.py) targets the earlier search implementation. It requires the opening file from the [drive experiments](experiments/drive/README.md) and a fresh output directory.

```sh
PYTHONPATH=. python3 experiments/signals/lmr_pilot.py build/lmr-pilot
```

## Parallel search

With multiple threads, Skaks uses Lazy SMP. Each persistent worker searches the full root with its own board, history and NNUE state. Helpers skip different intermediate depths and share moves and bounds through the transposition table. The coordinator handles root tablebases, manages the clock and chooses the move. Fixed-node searches stay single-threaded.

In [two eight-thread SPRTs](experiments/profile/README.md#independent-roots-in-clock-games), the independent-root prototype scored 66.98% and 70.69% against the previous move-splitting engine. Both passed the 0 versus +20 Elo test at 0.5 seconds plus 5 ms per move with 128 MiB hash per side. These results apply to fast self-play on the test machine. They do not establish an external rating or a gain at longer controls.

UCI node totals include work from all workers, which can revisit the same positions. Live totals include completed helper iterations. Final totals also include interrupted work. Depth and selective depth refer to the coordinator. The [parallel search tools](experiments/parallel/README.md) include a replay suite and a stress test for cancellation, thread-count changes and pondering.

<img src="assets/images/skaks-search-tree.png" alt="Skaks emblem with a king at the root of a chess search tree" width="360">

## Cross-compiling

The `linux-cross-x86_64` and `linux-cross-arm64` presets use Clang and target sysroots. Adjust the toolchain paths in [cmake/toolchains](cmake/toolchains/) for your environment.

```sh
cmake --preset linux-cross-x86_64
cmake --build --preset linux-cross-x86_64
```

## Credits and license

Skaks is distributed under the [GNU GPL v3](LICENSE). See the [Stockfish 18 evaluator notes](sf_nnue/stockfish18/README.md), [Stockfish authors](sf_nnue/stockfish18/AUTHORS) and [Fathom license](fathom/LICENSE).

![Chess artwork](assets/images/strip_bottom.png)
