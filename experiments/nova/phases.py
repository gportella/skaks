"""Summarize paired Fastchess move comments by phase, ignoring mate scores."""

from collections import defaultdict
from pathlib import Path
import re
from statistics import median
import sys

import chess.pgn

pattern = re.compile(r"([+-]?[0-9.]+)/(\d+) ([0-9.]+)s, n=(\d+), sd=(\d+)")


def summarize(path):
    counts = defaultdict(list)
    with path.open() as stream:
        while game := chess.pgn.read_game(stream):
            assert not game.errors
            line = list(game.mainline())
            for i in range(16, len(line) - 1, 2):
                pair = [pattern.match(n.comment) for n in line[i : i + 2]]
                if not all(pair):
                    continue
                # Both engines must still consider the game competitive.
                if any(abs(float(p[1])) > 2.0 for p in pair):
                    continue
                phase = min(3, (i // 2 - 8) // 15)
                for side, p in zip(("White", "Black"), pair):
                    counts[phase, game.headers[side]].append(
                        (int(p[2]), int(p[5]), round(1000 * float(p[3])), int(p[4]))
                    )
    print(
        path, "first_move engine samples median_depth median_sel median_ms median_nodes"
    )
    for (phase, engine), values in sorted(counts.items()):
        print(9 + 15 * phase, engine, len(values), *map(median, zip(*values)))


for filename in sys.argv[1:]:
    summarize(Path(filename))
