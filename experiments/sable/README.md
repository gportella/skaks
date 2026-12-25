# Skaks vs Sable on Apple Silicon

This study targets [Sable 3.0.0](https://github.com/Silverrzz/sable/releases/tag/v3.0.0) with Skaks main at `1b1751e`. Skaks used its Stockfish 18 networks. The baseline was byte-identical to the local Ponder release. No external engines or networks are bundled with the patches.

## Baselines

Each row uses the same 50 openings with reversed colors. The scores are from Skaks's perspective. The intervals resample complete opening pairs. These are fixed-length bullet matches.

| Opponent | Wins | Draws | Losses | Score | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Sable 3.0.0](https://github.com/Silverrzz/sable/tree/a82870facf2c84d2e38acfaf5f7ba1754643538b) | 24 | 28 | 48 | 38% | 30.5–45.5% |
| [Sable 3.0.50 development](https://github.com/Silverrzz/sable/tree/390165c9ed747fe3d66b5d8b4733af659f79c436) | 25 | 34 | 41 | 42% | 33–51.5% |
| [Obsidian dev-16.15](https://github.com/gab8192/Obsidian/tree/720614a61ed6201037516d555f0bd2f7e5aeae3c) | 0 | 17 | 83 | 8.5% | 4–13% |

Sable was built with release optimizations and native CPU features. The two NEON benchmarks matched their commits at 923,783 and 2,514,194 nodes. Obsidian used net89perm.bin and the SSSE3 path via [SSE2NEON](https://github.com/DLTcollab/sse2neon/tree/2272251cc3ad9cba8b8c47c4065811cfb396b802). The ARM build matched all 28 benchmark moves and 3,665,618 nodes of the x86 SSSE3 build. The separate x86 AVX2 build reproduced the commit's 3,497,901 nodes. Results are hardware and time-control specific.

## Experiments

- [Threat-aware ordering](moves.patch) uses three attack masks to rank quiet moves. A knight or bishop escaping a pawn attack gets a bonus. Rooks also consider minor pieces, and queens also consider rooks. Entering the same danger costs the corresponding bonus. This follows the idea in [Obsidian's move picker](https://github.com/gab8192/Obsidian/blob/720614a61ed6201037516d555f0bd2f7e5aeae3c/src/movepick.cpp#L60-L99). The history scale and placement in Skaks's staged picker are specific to Skaks.
- [Adaptive verification](search.patch) adjusts the depth of a second search after a reduced move beats alpha. A large surprise earns an extra ply. A marginal improvement after a reduction of at least two plies can save one ply outside the principal variation. The full-window PV search retains normal depth. See [Obsidian's LMR logic](https://github.com/gab8192/Obsidian/blob/720614a61ed6201037516d555f0bd2f7e5aeae3c/src/search.cpp#L1067-L1114).
- The combined build enables both interventions.
- [Shallow reverse futility](shallow.patch) tests depths one and two, where the release omits this cutoff. It requires a legal move, a non-PV null window, no check, no excluded moves and a non-mate score range. A position improving since two plies ago uses a smaller safety margin. Returning half the surplus follows [Obsidian](https://github.com/gab8192/Obsidian/blob/720614a61ed6201037516d555f0bd2f7e5aeae3c/src/search.cpp#L862-L869) and [Sable](https://github.com/Silverrzz/sable/blob/390165c9ed747fe3d66b5d8b4733af659f79c436/src/search/tree/pruning.rs#L218-L229).

- [Context history](context.hpp) accumulates quiet cutoff preferences by pawn structure and the piece destinations two, four and six plies back. The single-thread prototype uses a signed, hashed 128 KiB table per thread, reset on each search. Table collisions and the cost of updates are possible tradeoffs. The stack build combines it with shallow pruning.

## Reproduce

Use the existing Ninja release build, a corresponding `build/skaks`, Fastchess, python-chess and the 512-opening [TT study book](../search_lab/TT.md#reproduce). Build the tagged Sable checkout at `build/sable-comparison/stable` using `RUSTFLAGS="-C target-cpu=native" cargo build --release` in that directory. Run from the Skaks repository root with fresh output directories.

```sh
python3 experiments/sable/build.py
bash experiments/sable/match.sh 871254 50 release threat retry both shallow context stack
python3 experiments/sable/report.py 871254 threat retry both shallow context stack
python3 experiments/sable/losses.py "$(command -v stockfish)"
python3 experiments/sable/replay.py
python3 experiments/sable/study.py "$(command -v stockfish)"
```

Fastchess uses one thread and 32 MiB hash per engine, four concurrent games, 1 second plus 10 ms per move, 100 ms timeout allowance, 16 book plies and a 200-move cap. Skaks's internal opening book is off. Opponent move overhead is 5 ms. Test patches are applied to copies in `build/chase`. Each object is linked ahead of the release archive. The loss scripts use the new release PGN if present and otherwise read the original baseline PGN from `build/sable-comparison/stable-games`. The report verifies both colors and matching openings before computing paired intervals. Multiple candidates share the screen, so any lead needs independent confirmation.

## Results against Sable 3.0.0

All 100-game screens used the original opening pairs. The interval is the 95% paired bootstrap for the score difference in percentage points relative to the release. All six intervals include zero. No variant qualified for promotion.

| Variant | W/D/L | Score | Change interval | Reference matches / 28 | Mean depth |
| --- | --- | ---: | ---: | ---: | ---: |
| Release | 24/28/48 | 38% | — | 12 | 7.61 |
| Threat | 25/32/43 | 41% | −7.5 to +13.5 | 13 | 7.61 |
| Retry | 22/28/50 | 36% | −13.5 to +9 | 15 | 7.75 |
| Threat + retry | 25/32/43 | 41% | −6.5 to +12.5 | 11 | 7.61 |
| Shallow | 24/34/42 | 41% | −6.5 to +12.5 | 15 | 8.46 |
| Context | 22/32/46 | 38% | −9.5 to +10 | 14 | 7.64 |
| Context + shallow | 22/33/45 | 38.5% | −9 to +10 | 11 | 8.46 |

The last two columns come from separate single-thread replays at 60,000 nodes with 32 MiB hash. From each of the 48 release losses we selected the largest swing in Sable's consecutive numeric evaluations where it started at most 1.5 pawns ahead. Stockfish 18 proposed a move at 80,000 nodes and then evaluated both child positions independently at 80,000 nodes each. The 28 cases with a gap of at least 50 centipawns include 22 quiet alternatives, five captures and one non-capturing check. This sample is biased toward mistakes by the release. Agreement with Stockfish is diagnostic only. At 240,000 nodes the release matched 15 reference moves, repeating three original moves versus six at 60,000 nodes.

Open `build/chase/Sable-study.pgn` in a chess GUI to inspect the two continuations from each position. The reference line comes first. The variation begins with Skaks's actual move. Subsequent moves in both lines are Stockfish analysis.
