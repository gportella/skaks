# Fast Root Search

Enable with `setoption name Fast Root Search value true`. The setting applies
to subsequent searches, including timed play and pondering. To return to
the default, set it to `false`. For experiments, each of `SKAKS_QUIET_SCOUT`
and `SKAKS_ROOT_LMR` overrides its part of the option when present.

The search tests late quiet alternatives with a narrow window. From depth
five it can also reduce the initial probe by one or two plies, depending on
move number and how long the leading move has held its place. A reduced
probe that beats alpha gets a full-depth search. The leading moves, checks,
and aspiration retries keep their existing treatment. MultiPV and roots
with excluded moves skip both changes. Depth and selective depth reporting
are unchanged. A deeper iteration can still miss a tactic.

## Reproduce

Run from the repository root with python-chess installed. The timing runs
use the same executable for every setting. Set `SKAKS_BINARY` to override
the local frozen 0.23.0 path. Use a newly compiled executable for the
option test, which compares one-thread node counts and moves after toggling
the UCI switch against the environment controls.

```sh
python3 -B -m experiments.depth.check_option build/profile/use/src/skaks
python3 -B -m experiments.depth.race first 0 8 base quiet both
SKAKS_RACE_FIXED=3 python3 -B -m experiments.depth.race verify 8 12 base both
SKAKS_RACE_NODES=500000 python3 -B -m experiments.depth.race nodes 8 12 base both
SKAKS_RACE_NODES=5000000 python3 -B -m experiments.depth.race deep 8 12 base both
sh experiments/depth/play.sh
```

The timing sample contains 20 positions from earlier Skaks versus Sable
games, selected by `experiments.cuts.bench.positions`. Each search starts
with `ucinewgame`, eight threads and 128 MiB of hash. Order rotates for
each position. The first eight use `go depth 18` with a 3.5 second stop.
The other twelve use `go infinite` with a three second stop. JSON output
goes to `build/depth`.

The match script requires fastchess, the local frozen binary and the local
opening suite at `build/drive/game-book.pgn`. It creates a fresh
`build/depth/both` directory and refuses to overwrite an existing run.
Both players use eight threads, 128 MiB hash, and 0.5 seconds plus 5 ms
per move. The opening runs for 16 plies, then the engines play both colors.
The logistic SPRT tests 0 against +20 Elo with 5% error thresholds and a
64-pair cap. Reaching that cap alone does not establish a strength gain.

## Results against 0.23.0

The first eight searches reached depth 18 within 3.5 seconds on 5/8
positions by default, 5/8 with narrow windows alone and 8/8 with both
changes. The earliest runs had unusually low throughput, so the second
sample is the more useful comparison.

The paired match finished at 42 wins, 60 draws and 26 losses (56.25%).
All 128 games terminated normally. The final LLR was +1.73, inside the
±2.94 boundaries. The test stopped at its cap and remains inconclusive.
For each side's first ten moves after book, median time was 24 ms each.
Median depth rose from 9 to 10, median selective depth from 18 to 20,
and median nodes fell from 319,939 to 295,814.5. After move 40 out of
book, median depth was 9 for both players.

On the twelve held-out positions with three seconds each, both settings
had median depth 15, with 5/12 reaching depth 17 and 3/12 reaching 18.
Fast Root Search went deeper five times, tied three times and finished
shallower four times. Throughput varied from under 1 to roughly 15 million
nodes per second, including large swings between paired runs. These results
do not establish a repeatable wall-clock gain.

To isolate search efficiency, the same twelve positions were replayed
with a fixed node limit on one thread. At 500,000 nodes, median depth rose
from 11.5 to 13. Fast Root Search went deeper eight times, tied three times
and finished shallower once. The two settings picked the same move on
four positions, so strength should be judged in games.

At 5,000,000 nodes, median depth rose from 16 to 17. Fast Root Search went
deeper seven times, tied four times and finished shallower once. Both
settings agreed on eight moves. The number reaching depth 17 rose from
5/12 to 9/12, and depth 18 from 4/12 to 5/12. The first pair was replayed
because one search reached the external stop before its node budget.
Every retained search completed exactly 5,000,000 nodes.

The optimized development build passed 150 C++ tests and 60 ponder cycles.
At depth 9 from the starting position with one thread, the switch reduced
nodes from 61,364 to 21,683. Disabling it restored the original count.
Both chose e2e4.

## Limited Stockfish 18

The external tests used the frozen Fast Root Search build in
`build/ponder/releases/fast-root/skaks` with the option enabled, before
the forced-reply experiment. Both sides had one thread, 128 MiB of hash
and 1 second plus 10 ms per move. Fastchess ran four games at a time,
reversing colors after 16 opening plies. Stockfish had UCI_LimitStrength
enabled and the indicated UCI_Elo value. These settings are opponent
labels. Scores apply to this clock, hardware and book.

The logistic SPRT tested 0 against +20 Elo, alpha and beta 0.05. At 3000,
the first 64 pairs scored 59 wins, 36 draws and 33 losses (LLR +1.73).
We resumed from that configuration with the cap raised to 192 pairs,
keeping the hypotheses, seed, scoring and engines. The extended total
includes the original games. The independent PGN check uses only
completed color pairs and checks that every opening occurs once per color.

## Loss review and forced moves

Before extending the match we selected one position per loss from the
first two runs. We used the steepest drop between consecutive Skaks
evaluations starting within 1.5 pawns of equality. Unrestricted Stockfish
18 received 100,000 nodes for its choice and another 100,000 restricted
to the played move. At least 100 cp separated different choices in 32 of
54 cases. In 29 of those 32, the suggested alternative was a nonchecking
noncapture. Eight positions already scored at most −150 cp with best play.
This selected sample cannot establish a cause or measure how often Skaks
misses quiet moves overall.

We replayed those FENs cold at the original Skaks node count and four
times that count. Exact move agreements with the reviewer were 12 and 17
for Fast Root Search, 12 and 19 for depth-scaled capture pruning, 14 and
15 for protecting forcing captures, 12 and 17 for ordering checks first,
10 and 15 for root effort ordering, and 14 and 13 for scaled reverse
futility. The replay is a screening tool. Different good moves can disagree.

The subsequent working build limits Fast Root Search to four plies on
a single legal reply with a game clock and skips helper dispatch there.
Pondering, MultiPV, exclusions, fixed move time, node limits and untimed
analysis retain the existing search. The 216 forced turns consumed 2.863
seconds of 398.42 seconds recorded for Skaks across the initial games.
On a cold eight-thread replay with one second plus 10 ms, all replies
were legal and the median reported time was 1 ms in each set. This
checks the shortcut, without estimating its Elo impact.

| Stockfish limit | W | D | L | Score | LLR | Result |
|---|---:|---:|---:|---:|---:|---|
| 2900 | 75 | 30 | 21 | 71.43% | +2.96 | H1 accepted |
| 3000 | 100 | 57 | 51 | 61.78% | +2.96 | H1 accepted |

All 334 games paired correctly. Five draws were adjudicated at the move
limit. There were no time losses.

Run the following from the repository root with fastchess, Stockfish 18,
python-chess and the local binaries and books. Only resume a capped,
undecided 3000 run. Keep match directories separate from earlier runs.

```sh
sh experiments/depth/stockfish.sh
sh experiments/depth/extend.sh 3000
python3 -B experiments/depth/verify_match.py build/depth/sf2900 build/depth/sf3000-long
for level in 2900 3000; do
  dir=build/depth/sf$level
  python3 -B experiments/depth/losses.py "$dir/games.pgn" 128 >"$dir/losses.txt"
done
python3 -B experiments/depth/classify.py build/depth/sf2900 build/depth/sf3000
python3 -B experiments/depth/replay.py build/depth/sf2900/losses.txt build/depth/sf3000/losses.txt
SKAKS_BINARY=build/release/src/skaks python3 -B experiments/depth/forced.py build/depth/sf2900/games.pgn build/depth/sf3000/games.pgn
sh experiments/depth/see.sh
python3 -B experiments/depth/verify_match.py build/depth/see
```

The depth-scaled capture filter scored 24 wins, 72 draws and 32 losses
against Fast Root Search alone at 0.5 + 0.005 with one thread and 128 MiB
per side (46.88%, LLR −1.90, capped). The switch stays off.

For round 42 with Black against the 3000 setting, unrestricted Stockfish
at one million nodes scored 22...Qb3 at +25 cp for Black and the played
22...d5 at −232 cp after 23.Reb1. At the logged 60,097 nodes, Skaks found
Qb3 from a fresh FEN, the full move sequence, and after replaying its own
earlier turns using their logged node budgets. Clearing the hash or
resetting the game also yielded Qb3. Fixed nodes cannot reproduce the
exact clock interrupts or search state, so this does not isolate a cause.
Run `python3 -B experiments/depth/history.py build/depth/sf3000/games.pgn`.

## Fast Root against Sable 3.0.0

Frozen Fast Root build, 1 thread and 128 MiB per side, 5 ms Sable Move
Overhead, 100 ms fastchess allowance, four games in parallel. Each run
uses the same opening sequence, paired by color. Do not pool the runs.
Both logistic tests of 0 versus +20 Elo crossed the +2.94 threshold.

| Clock | W / D / L | Score | LLR | Sable flags | Score on pairs without flags |
|---|---|---:|---:|---:|---:|
| 1 + 0.01 | 70 / 59 / 35 | 60.67% | +3.06 | 20 | 55.28% (71 pairs) |
| 1 + 0.03 | 90 / 19 / 19 | 77.73% | +2.97 | 64 | 47.50% (20 pairs) |

The last column drops both games whenever either game in a pair ended on
time. This is a selected subset, useful only for sensitivity analysis.
Neither result settles relative chess strength. The first run recorded
no zero-depth, zero-node Sable replies in 12,467 turns. Sable's UCI loop
drains worker events before waiting up to 20 ms for another input line.
Delayed move delivery is plausible. This does not isolate a cause and
machine load varied. Do not compare these numbers directly to the older
32 MiB match on a different opening suite.

## Search cost trials

`build_trials.py` builds two isolated variants using the current release
objects, without profile-guided optimization. Both passed 151 tests.
The first variant tries a null window after the first root move, including
forcing moves and retries, when alpha is outside the mate bands. A result
above alpha is verified at full window. MultiPV and excluded roots are
unchanged. The second variant increases the per-thread NNUE score cache
from 16,384 to 262,144 entries (3.75 MiB extra per worker).

We rotated the three builds on 20 positions for three passes each with
Fast Root Search on, one thread and 128 MiB hash. Each ratio is the median
across positions of the median of three paired ratios, using UCI time.

| Depth | Base median nodes | Root PVS median nodes | Sable median nodes | PVS time ratio | Cache time ratio |
|---|---:|---:|---:|---:|---:|
| 8 | 30,464.5 | 19,634 | 9,476.5 | 0.646 | 0.956 |
| 10 | 75,144.5 | 54,337.5 | — | 0.798 | 0.961 |

The larger cache matched the baseline's score, PV and nodes at both
checkpoints for every search. PVS reduced time on 17/20 positions at
depth 8 and 12/20 at depth 10. Sable ran only on the first pass, through
depth 8. Engines count nodes differently. Timings are local estimates.

```sh
sh experiments/depth/sable.sh
sh experiments/depth/sable30.sh
python3 -B experiments/depth/verify_match.py build/depth/sable build/depth/sable30
python3 -B experiments/depth/timeouts.py build/depth/sable*/games.pgn
python3 -B experiments/depth/telemetry.py build/depth/sable*/games.pgn
cmake --build build/release --target skaks chess_engine_tests
python3 -B experiments/depth/build_trials.py
python3 -B experiments/depth/compare.py
sh experiments/depth/pvs.sh
python3 -B experiments/depth/verify_match.py build/depth/pvs-match
```

In 256 paired games at 0.5 + 0.005 with one thread and 128 MiB hash per
side, broader root PVS scored 78 wins, 101 draws and 77 losses against
Fast Root Search (50.20%, LLR −0.67). The SPRT hit its cap inside the
boundaries. There was one adjudication and no time losses. Neither trial
was deployed to the playing engine.

## Onyx endgame regression

The original 60+0 game reached a black pawn on h2 against a bare king
with 60 ms left at move 120. Black promoted at move 157 with 1 ms left.
Ponder sent zero black time from move 158 onward and awarded White the
game after 177.Ke5. The recorded result is preserved.

With the complete three- through five-piece [Lichess Syzygy tables](https://tablebase.lichess.ovh/tables/standard/)
installed, run `python3 -B experiments/depth/convert.py build/ponder/skaks-release/src/skaks`.
It queries both sides with fresh FENs and checks each move for legality
and tablebase use. The three sample conversions from Black's moves 101,
120 and 177 reached mate in 27, 11 and 13 plies, respectively. These
are sample tablebase lines. DTZ optimizes progress toward a capture or
pawn move, and does not guarantee the shortest mate or a clock result.

The companion `ponder-clock.patch` targets the Ponder fork's Rust backend.
It checks the flag before committing a human, engine or opening book move,
including before adding any increment. The periodic clock uses the same
adjudication and tests whether the player with time left has mating
material. Run `cargo test --release --locked flag_tests` in src-tauri.

## Clock-fix campaign

Run from the repository root with fastchess and python-chess available.
The first three matches use the optimized clock-fix executable that
En Croissant Ponder launches. Fast Root is explicitly enabled on the
Skaks side. The control in `fast` uses that same file with the option off.
The local opponents live under Ponder's engines directory. The scripts
refuse to overwrite existing match directories.

```sh
sh experiments/depth/campaign.sh fast
sh experiments/depth/campaign.sh sable
sh experiments/depth/campaign.sh onyx
cmake --build build/release --target skaks chess_engine_tests
python3 -B experiments/depth/check_logging.py build/release/src/skaks
python3 -B experiments/depth/build_trials.py campaign
for variant in control protect cache; do
  build/campaign/$variant-tests
done
sh experiments/depth/campaign.sh quiet
python3 -B experiments/depth/verify_match.py build/campaign/{fast,sable,onyx,quiet}
python3 -B experiments/depth/cache_workers.py
```

All players have one thread and 128 MiB of hash in matches. Openings
are reversed after 16 plies, with a shared seed for comparability across
runs. The logistic hypotheses are 0 and +20 Elo, with 5% error thresholds.
The external matches use 5 + 0.1 with 32 pairs each. Sable has its default
100 ms move overhead and Onyx has its own book disabled. The two internal
tests use 0.5 + 0.005 with caps of 256 pairs for Fast Root and 128 for
quiet replies. The quiet test compares two ordinary Release builds with
Fast Root enabled. It subtracts 0.5 from the reduction before rounding
when the child depth is at least three and the continuation score is at
least 64. Search settings otherwise match.

Run the cache experiment after the games finish to avoid CPU contention.
A single-thread check compares scores, principal variations and node
counts at depth 10. Four alternating passes at depth 13 use eight threads.
For each metric, take the median cache/control ratio per position,
then the median across 20 positions. The larger cache adds 30 MiB across
eight workers. Multi-threaded runs may explore different trees.

### Internal match results

| Trial | Wins | Draws | Losses | Score | LLR |
|---|---:|---:|---:|---:|---:|
| Fast Root against clock-fix default | 176 | 187 | 149 | 52.64% | +1.20 |
| Continuation-based quiet protection against Fast Root | 80 | 89 | 87 | 48.63% | −1.44 |

Neither crossed ±2.94. On the first ten turns by each side after book,
median reported depth rose from seven to eight at 24 ms with Fast Root.
Over the following twenty turns it rose from six to eight at 13 ms.
The next two commands measure depth in games on the same initial positions
and work at a common reported depth, respectively.

```sh
python3 -B experiments/depth/paired_depth.py build/campaign/{fast,sable,onyx}/games.pgn
python3 -B experiments/depth/opening_cost.py
```

With a cold hash per search at depth 13 on the first 16 distinct Sable
openings, median node counts were 814,199 for the default, 276,657 for
Fast Root, 84,860 for Sable and 240,608 for Onyx. Taking the ratio within
each position before aggregating, the median default/Fast Root ratio
was 2.41. Sable/Fast Root was 0.31 and Onyx/Fast Root was 0.81. Engines
can count nodes and depth differently. The replay overlapped other games,
so wall-clock comparisons are particularly sensitive to scheduling.

### Longer-clock opponents

| Opponent | Skaks wins | Draws | Skaks losses | Skaks score | LLR |
|---|---:|---:|---:|---:|---:|
| Sable 3.0.0 | 29 | 18 | 17 | 59.38% | +0.62 |
| Onyx 2.0 | 19 | 24 | 21 | 48.44% | −0.44 |

Neither crossed a boundary. All 32 color pairs per opponent were complete.
There were zero time forfeits, with one move-limit draw against Onyx.
Both matches ran concurrently and overlapped other tests. Machine throughput
varied, so treat these as preliminary. The median paired depth difference
on the first turn out of book was −3 plies against Sable and −0.5 against
Onyx. Fast Root gained two plies against the off setting on the same
measurement across the 256 internal pairs.

### Cache decision

The one-thread control matched scores, PV and nodes on 20/20 positions.
Median elapsed search time increased 4.4% on the single pass. Across the
four eight-thread passes, the larger cache took 1.9% longer by both UCI
and wall time, with 1.4% higher NPS and 6.7% more nodes by the separate
median ratios. Only 8/20 positions got faster. A separate Skaks process
was using the machine during benchmarking. This gives insufficient reason
to spend 30 MiB more at eight threads. Keep 16,384 entries per worker.

## Selectivity follow-up

```sh
sh experiments/depth/extend_opponent.sh sable
sh experiments/depth/extend_opponent.sh onyx
python3 -B experiments/depth/selectivity.py
for variant in control root quietsee adaptive; do
  build/selectivity/$variant-tests
done
python3 -B experiments/depth/selectivity_cost.py
for variant in root quietsee adaptive; do
  sh experiments/depth/campaign.sh "$variant"
done
sh experiments/depth/extend_root.sh
python3 -B experiments/depth/verify_match.py build/campaign/{sable,onyx}-long build/selectivity/{root-long,quietsee-match,adaptive-match}
```

The two external runs resume saved tournaments at game 65. Each raises
the cap to 64 pairs and concurrency from two to four. The resumed PGNs
include the original 64 games per opponent. The internal trials use the
same opening sequence with three games in parallel at 0.5 + 0.005.
All three compare against a matched Release build with Fast Root enabled.
Trials ran alongside the external matches, so machine load varied.

| Trial | Change | Median node change at depth 11 | Positions with fewer nodes / 20 |
|---|---|---:|---:|
| Root | Scout the second and third eligible quiet moves after two stable iterations. Reduce late challengers one ply less when history reaches 64. | −3.3% | 10 |
| Quiet SEE | Skip late nonchecking quiet moves losing more than 65 cp per ply at depths 1–4 outside PV and check. | +3.6% | 9 |
| Adaptive | Adjust the late quiet move allowance using improvement, history and continuation. Exempt checks from the late move limit. | +6.2% | 8 |

The first 128 root games scored 42 wins, 55 draws and 31 losses
(54.30%, LLR +0.83). The positive screen prompted an exploratory
continuation to a cap of 256 pairs. It includes the screen and is not
an independent replication. The variants are built from isolated patches
under `build/selectivity`. No new switches are needed in the playing engine.

| Trial or opponent | Skaks wins | Draws | Skaks losses | Score | Final LLR |
|---|---:|---:|---:|---:|---:|
| Root refinement | 158 | 204 | 150 | 50.78% | −0.70 |
| Quiet SEE | 42 | 47 | 39 | 51.17% | −0.05 |
| Adaptive | 42 | 48 | 38 | 51.56% | +0.03 |
| Sable 3.0.0 | 42 | 46 | 40 | 50.78% | −0.13 |
| Onyx 2.0 | 49 | 41 | 38 | 54.30% | +0.60 |

All five reached their caps within ±2.94. All pairs were complete with
zero time forfeits. The table counts 1,024 games, including 128 external
games from the earlier campaign. None of the three internal trials
improved median paired first-turn depth. The external games used the
original Fast Root option. Skaks trailed Sable by four plies and Onyx by
one on the same measurement. Keep the existing defaults.
