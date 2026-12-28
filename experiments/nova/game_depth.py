"""Measure depth at adjacent plies of the same games, skipping book and unmatched moves."""

from collections import defaultdict
from pathlib import Path
import re
from statistics import median
import sys
import chess.pgn


def compare(path):
    samples = defaultdict(list)
    with path.open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            nodes = list(game.mainline())[16:]
            for i in range(0, len(nodes) - 1, 2):
                depths = [re.search(r"/(\d+)\s", n.comment) for n in nodes[i : i + 2]]
                if all(depths):
                    for color, match in zip(("White", "Black"), depths):
                        samples[game.headers[color]].append(int(match[1]))
    for name, values in samples.items():
        print(
            path,
            name,
            len(values),
            "median depth",
            median(values),
            "depth over 128",
            sum(v > 128 for v in values),
        )


for filename in sys.argv[1:]:
    compare(Path(filename))
