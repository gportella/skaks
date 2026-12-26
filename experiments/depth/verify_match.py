"""Reconcile completed, reversed opening pairs with fastchess scores."""

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import chess.pgn

for path in map(Path, sys.argv[1:]):
    pairs = defaultdict(dict)
    with (path / "games.pgn").open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            white = game.headers["White"] == "Skaks"
            pts = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[game.headers["Result"]]
            opening = tuple(game.mainline_moves())[:16]
            assert white not in pairs[opening]
            pairs[opening][white] = (
                pts if white else 1 - pts,
                game.headers["Termination"],
            )
    results = [x for pair in pairs.values() if len(pair) == 2 for x in pair.values()]
    scores = Counter(x[0] for x in results)
    log = (path / "match.log").read_text()
    assert "Finished match" in log
    assert tuple(
        map(
            int,
            re.findall(r"Games: (\d+), Wins: (\d+), Losses: (\d+), Draws: (\d+)", log)[
                -1
            ],
        )
    ) == (len(results), scores[1], scores[0], scores[0.5])
    print(
        path,
        len(results),
        scores,
        Counter(x[1] for x in results),
        len(pairs) - len(results) // 2,
        "unpaired",
    )
