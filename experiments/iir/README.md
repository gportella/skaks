# Internal iterative reductions

The control is the current release with Syzygy fixes and the NNUE evaluation cache. Without a cached principal variation (PV) move, it tries internal iterative deepening (IID) from depth three. A successful IID supplies the move and prevents the fallback reduction. All trials remove IID. They preserve the exclusion-search guard.

* `pv` keeps the existing one-ply reduction at PV nodes from depth two.
* `pvcut` reduces PV and expected cut nodes from depth four.
* `internal` adds a root exemption to `pvcut`.

## Search cost

The [speed benchmark](../speed/bench.py) searched 20 opening exits twice in opposite orders, with one thread and 32 MiB hash. Each search started cold. Times are medians over both passes. Node totals use one pass. A reduced search can reach the same reported depth with less work and choose a different move.

| Build | Depth 3 nodes | Depth 5 ms | Depth 8 nodes | Depth 8 ms | Changed best moves at depth 8 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control | 73,247 | 5.85 | 1,361,598 | 35.15 | 0/20 |
| pv | 73,247 | 5.85 | 1,267,608 | 32.43 | 3/20 |
| pvcut | 73,247 | 6.34 | 1,322,389 | 35.04 | 5/20 |

## Regression

Both unguarded trials fail `SearchWorkers.ReusesHelperAfterCancellationAndReplacesItOnReset`. That test searches to depth five without a transposition table. Reducing the root to four prevents a split at the minimum split depth of five. The internal-only trial passes all 142 tests with KQvK fixtures enabled.

## Games

Fastchess used 12,000 nodes per move, one thread per engine, 32 MiB hash, no book inside the engine, and both colors of each 16-ply opening. The screens used the same 50 opening pairs. The confirmation book has 391 distinct opening exits with no overlap with those 50. Only the pvcut confirmation used an SPRT, with logistic hypotheses 0 and +20 Elo, 5% errors and a cap of 300 pairs.

| Trial | Wins | Draws | Losses | Score |
| --- | ---: | ---: | ---: | ---: |
| pv | 27 | 41 | 32 | 47.50% |
| pvcut | 32 | 42 | 26 | 53.00% |
| internal | 32 | 42 | 26 | 53.00% |
| pvcut confirmation | 194 | 209 | 197 | 49.75% |

All 100 internal games reproduced the corresponding pvcut move sequences exactly. Count these as a regression check only. The confirmation reached its cap at LLR −2.01 with boundaries ±2.94. All 600 games ended normally. Keep the existing release search. This experiment provides no evidence that deleting IID solves the early depth gap.

## Reproduction

Use a fresh build/iir-review directory, a configured Ninja release, Fastchess, python-chess and the opening files from the drive and budget experiments. Set SKAKS_TEST_SYZYGY to the KQvK fixture directory for the four optional tablebase tests.

```sh
python3 experiments/iir/build.py
build/iir-review/internal-tests
sed 's@work = build / "speed"@work = build / "iir-review"@' experiments/speed/bench.py > build/iir-review/bench.py
python3 build/iir-review/bench.py depth 2 release pvcut pv
sh experiments/iir/play.sh pvcut
sh experiments/iir/play.sh pv
sh experiments/iir/play.sh internal
sh experiments/iir/play.sh confirm
```
