"""Audit fastchess move comments for missing searches and depth gaps."""

import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

import chess.pgn

for path in map(Path, sys.argv[1:]):
    groups = defaultdict(list)
    with path.open() as f:
        while game := chess.pgn.read_game(f):
            for turn, n in enumerate(list(game.mainline())[16:]):
                player = game.headers["White" if turn % 2 == 0 else "Black"]
                match = re.search(r"/(\d+) ([0-9.]+)s, n=(\d+)", n.comment)
                if match:
                    depth, seconds, nodes = match.groups()
                    groups[player].append(
                        (int(depth), float(seconds), int(nodes), turn // 2)
                    )
    print(path)
    for player, rows in groups.items():
        print(
            player,
            len(rows),
            "zero depth and nodes",
            sum(d == 0 and nodes == 0 for d, _, nodes, _ in rows),
        )
        for phase in [0, 1, 2]:
            group = [
                (d, round(t * 1000), nodes)
                for d, t, nodes, turn in rows
                if (turn >= 10) + (turn >= 30) == phase
            ]
            if group:
                print(
                    phase,
                    len(group),
                    "median depth ms nodes",
                    *[median(col) for col in zip(*group)],
                )
