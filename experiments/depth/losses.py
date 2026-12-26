"""Locate and replay the steepest Skaks evaluation drops in lost games."""

import re
import sys
from pathlib import Path
from statistics import median

import chess.engine
import chess.pgn


def losses(path):
    with path.open() as f:
        while game := chess.pgn.read_game(f):
            white = game.headers["White"] == "Skaks"
            if game.headers["Result"] != ("0-1" if white else "1-0"):
                continue
            turns = []
            for n in list(game.mainline())[16 + int(not white) :: 2]:
                m = re.search(r"([+-]?\d+\.\d+)/(\d+) ([\d.]+)s, n=(\d+)", n.comment)
                if m:
                    turns.append((float(m[1]), int(m[2]), int(m[4]), n))
            options = [
                (a[0] - b[0], a)
                for a, b in zip(turns, turns[1:])
                if -1.5 <= a[0] <= 1.5 and a[0] > b[0] and b[3].ply() == a[3].ply() + 2
            ]
            if options:
                yield max(options, key=lambda pair: pair[0])


rows = list(losses(Path(sys.argv[1])))
for phase in (0, 1, 2):
    group = [
        (drop, depth, nodes, n)
        for drop, (_, depth, nodes, n) in rows
        if (n.ply() > 56) + (n.ply() > 96) == phase
    ]
    if group:
        print(
            "phase",
            phase,
            "losses",
            len(group),
            "median depth, nodes, drop",
            median(row[1] for row in group),
            median(row[2] for row in group),
            median(row[0] for row in group),
        )
if len(sys.argv) > 2:
    with chess.engine.SimpleEngine.popen_uci("stockfish") as sf:
        for drop, (score, depth, nodes, n) in sorted(rows, key=lambda x: -x[0])[
            : int(sys.argv[2])
        ]:
            b = n.parent.board()

            def analyse(root_moves):
                info = sf.analyse(
                    b, chess.engine.Limit(nodes=100000), root_moves=root_moves, game=n
                )
                return info["score"].relative.score(mate_score=10000), info["pv"][0]

            best, move = analyse(None)
            played, _ = analyse([n.move])
            print(
                n.game().headers["Round"],
                n.ply(),
                depth,
                nodes,
                n.move,
                move,
                best,
                played,
                b.fen(),
                flush=True,
            )
