"""Cold fixed-node replay of large Stockfish-confirmed misses."""

import os
import sys
from pathlib import Path
from statistics import median

import chess
import chess.engine

positions = []
for file in sys.argv[1:]:
    for row in Path(file).read_text().splitlines():
        if not row or not row[0].isdigit():
            continue
        rnd, ply, d, n, played, best, a, b, fen = row.split(maxsplit=8)
        if int(a) - int(b) >= 100 and played != best:
            positions.append((chess.Board(fen), int(n), best))
print(len(positions), "positions", median(n for _, n, _ in positions), "median nodes")
for key in [
    "default",
    "fast",
    "SKAKS_PROTECT_FORCING_CAPTURES",
    "SKAKS_SCALE_SEE",
    "SKAKS_PRIORITIZE_CHECKS",
    "SKAKS_ROOT_ORDER",
    "SKAKS_SCALE_RFP",
]:
    env = dict(os.environ, SKAKS_UCI_LOG=os.devnull)
    if key.startswith("SKAKS_"):
        env[key] = "1"
    with chess.engine.SimpleEngine.popen_uci(
        ["build/ponder/releases/fast-root/skaks", "--uci", "--no-polyglot"], env=env
    ) as e:
        e.configure({"Fast Root Search": key != "default", "Hash": 128, "Threads": 1})
        for scale in [1, 4]:
            answers = []
            depths = []
            for board, n, best in positions:
                info = e.analyse(
                    board, chess.engine.Limit(nodes=max(1000, n * scale)), game=object()
                )
                answers.append(int(info["pv"][0].uci() == best))
                depths.append(info["depth"])
            print(
                key,
                scale,
                sum(answers),
                median(depths),
                "".join(map(str, answers)),
                flush=True,
            )
