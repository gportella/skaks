"""Prepare counter-free matched builds and a disjoint opening book."""

from experiments.depth import build_trials as trials
import chess.pgn
from .measure import launch, search, positions
from contextlib import ExitStack
import json

work = trials.root / "build/tree"
trials.work = work


def opening(game):
    assert not game.errors
    b = game.board()
    moves = iter(game.mainline_moves())
    for _ in range(16):
        b.push(next(moves))
    return b.epd()


with (work / "extended-REDUCE/games.pgn").open() as pgn:
    seen = {opening(g) for g in iter(lambda: chess.pgn.read_game(pgn), None)}
count = 0
with (
    (trials.root / "build/drive/game-book.pgn").open() as book,
    (work / "fresh.pgn").open("x") as out,
):
    while game := chess.pgn.read_game(book):
        key = opening(game)
        if key in seen:
            continue
        seen.add(key)
        count += 1
        print(game, file=out, end="\n\n")
print("fresh", count, flush=True)
assert count >= 256
trials.variant("reference", "src/search.cpp", [])
trials.variant(
    "reduced",
    "src/search.cpp",
    [
        (
            "  if (!restricted_search && !has_cached_move && is_pv) {",
            """  // At an interior TT miss, limit search effort until a move emerges.
  const bool reduce_missing = tt && !restricted_search && !has_cached_move &&
      depth >= 4 && ply_from_root > 0 && alpha > -MATE_BOUND && beta < MATE_BOUND &&
      !scratch.nnue_adapter->in_check(board, stm);
  if (!reduce_missing && !restricted_search && !has_cached_move && is_pv) {""",
        ),
        (
            "  if (!restricted_search && !has_cached_move && is_pv && depth >= 2) {",
            """  if (reduce_missing) {
    depth -= 2;
  } else if (!restricted_search && !has_cached_move && is_pv && depth >= 2) {""",
        ),
    ],
)

rows = json.loads((work / "shape.json").read_text())
assert len(rows) == len(positions)
for n, key in (("reference", "base"), ("reduced", "reduce")):
    with ExitStack() as stack:
        p = launch(stack, "skaks", override=work / n)
        for fen, row in zip(positions, rows):
            data = search(p, "fen " + fen, 12)
            assert all(data[k] == row[key][k] for k in ("nodes", "move")), (n, fen)
    print("verified", n, flush=True)
