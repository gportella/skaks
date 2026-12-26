"""Compare points on identical opening pairs, including each color."""

import sys
from pathlib import Path
from statistics import mean, stdev
import chess.pgn


def results(opponent, version):
    path = Path("build/replies") / f"{opponent}-{version}"
    pairs = {}
    with (path / "games.pgn").open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            tags = game.headers
            assert {tags["White"], tags["Black"]} == {"Skaks", opponent.title()}
            white = tags["White"] == "Skaks"
            pts = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[tags["Result"]]
            node = game
            for _ in range(16):
                node = node.next()
                assert node.comment == "book"
            pair = pairs.setdefault(node.board().epd(), {})
            assert white not in pair
            pair[white] = pts if white else 1 - pts
    assert len(pairs) == 32 and all(len(p) == 2 for p in pairs.values())
    return {key: mean(p.values()) for key, p in pairs.items()}


for rival in ("sable", "onyx"):
    base = results(rival, "base")
    candidate = results(rival, sys.argv[1])
    assert base.keys() == candidate.keys()
    delta = [candidate[k] - base[k] for k in base]
    print(
        rival,
        "control",
        mean(base.values()),
        "candidate",
        mean(candidate.values()),
        "delta",
        mean(delta),
        "paired SE",
        stdev(delta) / len(delta) ** 0.5,
    )
