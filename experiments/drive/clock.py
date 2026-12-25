"""Summarize both engines' reported search depth and work after book."""

from collections import defaultdict
from pathlib import Path
import re
import statistics
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
for match in (
    "sable-comparison/stable-games",
    "drive/combined-sable",
    "drive/combined-nodes",
):
    rows = defaultdict(list)
    with (build / match / "games.pgn").open() as f:
        while g := chess.pgn.read_game(f):
            assert not g.errors and g.headers["Termination"] != "time forfeit"
            for i, n in enumerate(list(g.mainline())[16:56]):
                m = re.search(r"/(\d+) ([0-9.]+)s, n=(\d+)", n.comment)
                if m:
                    player = g.headers["White" if i % 2 == 0 else "Black"]
                    rows[player].append((int(m[1]), float(m[2]) * 1000, int(m[3])))
    for player, line in sorted(rows.items()):
        depths, ms, nodes = zip(*line)
        print(
            match,
            player,
            len(line),
            "median depth, ms, nodes",
            *[statistics.median(v) for v in (depths, ms, nodes)],
            "aggregate nps",
            round(1000 * sum(nodes) / sum(ms)),
        )
