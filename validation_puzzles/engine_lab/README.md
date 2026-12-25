# Critical moves from Skaks games

Open [dev-questions.pgn](dev-questions.pgn) for 49 positions without answers and [dev.pgn](dev.pgn) for solutions with alternatives. Match them by event ID. The 35 test positions are reserved for confirmation. Each split also contains EPD for the existing puzzle runner and JSON Lines with source game, ply, scores and search lines. Score only the first move. The displayed continuation is one example.

| Development benchmark | 12,000 nodes | 60,000 nodes | 240,000 nodes |
| --- | ---: | ---: | ---: |
| Original release | 20/49 | 35/49 | 43/49 |
| Tuned pruning | 21/49 | 37/49 | 43/49 |

Both use one thread, 32 MiB hash, a new UCI game per position and the original node convention. The test set was checked for file validity and answer consistency without benchmarking Skaks on it. Related positions may have been seen during earlier matches. Selection favors mistakes in Skaks games, so these results cannot be converted to Elo.

## Selection

From 1,288 local games we excluded time forfeits and took up to three large swings per game based on the opponent's consecutive scores. After removing duplicate piece layouts, 2,811 candidates remained. We grouped positions by piece layout after 16 opening plies and assigned whole groups to development or test by SHA-256. No puzzle layout overlaps the earlier 1,000 CSV puzzles after their setup moves or the 48 Sable loss positions.

Stockfish 19 screened with two principal variations at 12,000 nodes and had to confirm the same missed move at 120,000 nodes. Its best move needed a lead of at least 75 centipawns. We used the last depth with complete exact scores for both lines. Obsidian dev-16.15 had to choose that move at 100,000 nodes. We also searched each child separately with Obsidian at 40,000 nodes, requiring a 50-centipawn advantage over both the played move and Stockfish's 120,000-node runner-up. Of 109 survivors, 84 retained the same move and a 75-centipawn lead in a 400,000-node Stockfish confirmation. The engines can still be wrong. Neither absolute uniqueness nor a forced continuation is guaranteed.

## Run from the repository root

Requires python-chess. The checked-in files suffice for benchmarking. The optional generation steps below need the original local match PGNs. The generator assumes Fastchess score comments from the moving side's perspective, standard initial positions and 16 book plies. Export replaces the generated datasets.

```sh
lab=validation_puzzles/engine_lab
python3 "$lab/bench.py" build/skaks --nodes 12000 60000 240000
python3 "$lab/bench.py" experiments/drive/skaks-tuned --uci-launcher --nodes 12000 60000 240000
```

```bash
lab=validation_puzzles/engine_lab
d="$HOME/Library/Application Support/org.encroissant.ponder/engines"
sf="$d/stockfish/stockfish-macos-universal"
python3 "$lab/mine.py" --obsidian "$d/obsidian/obsidian-arm" --stockfish "$sf" \
  build/sable-comparison/{obsidian,stable,source}-games/games.pgn \
  build/drive/{tuned-confirm,scout-2-match,scout-3-match,scout-5-match,scout-history64-match,release-nodes,tuned-nodes}/games.pgn
python3 "$lab/confirm.py" "$sf"
python3 "$lab/export.py"
```

## Expanded collection

The [expanded study](expanded/dev.pgn) and [positions without answers](expanded/dev-questions.pgn) include the original puzzles with their existing IDs. The new split contains 682 development and 361 reserved positions across 937 opening groups. There are 601 quiet moves, 372 non-checking captures and 70 checks. Checks take precedence over capture classification. Development positions are for diagnosis. Match results determine strength.

The expansion used 229 batches of 150 candidate positions from previous Fastchess games. The source manifest lists the archived match files. The generator grouped candidates by score swing, trying 110–400 centipawn swings first. It excluded the original 84 layouts, the previous CSV positions after setup moves and the Sable loss study. The same two engines and verification thresholds yielded 959 new positions. The number of completed batches can vary slightly depending on worker completion order.

To check the supplied files, run the following command from the repository root with python-chess installed.

```sh
python3 validation_puzzles/engine_lab/check.py
```

To regenerate using the local match archive and engines from En Croissant Ponder, use a fresh build/puzzle-scale cache when changing engines, PGNs or filters. The scripts resume completed batches from that directory.

```sh
lab=validation_puzzles/engine_lab
python3 "$lab/extract.py"
python3 "$lab/scale.py"
python3 "$lab/export.py" --expanded
python3 "$lab/check.py"
```

The first 160 additional development positions provide the paired comparison in `experiments/drive/paired.py`. The expanded benchmark defaults to development positions.

```sh
python3 validation_puzzles/engine_lab/bench.py build/release/src/skaks --expanded --skip 49 --count 160
```
