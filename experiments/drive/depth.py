"""Measure UCI depth and selective depth on the same book exits."""

import chess.engine
import chess.pgn
import os
from pathlib import Path
import statistics
import sys

build = Path(__file__).resolve().parents[2] / "build"
with (build / "drive/holdout.pgn").open() as f:
    boards = [chess.pgn.read_game(f).end().board() for _ in range(20)]
limit = (
    chess.engine.Limit(depth=6)
    if "--six" in sys.argv
    else chess.engine.Limit(nodes=int(os.getenv("DEPTH_NODES", "60000")))
)
controls = {}
for name in (arg for arg in sys.argv[1:] if arg != "--six"):
    variant = name in ("unique", "double")
    cmd = {
        "leaf": [str(build / "chase/leaf"), "--uci", "--no-polyglot"],
        "sable": [str(build / "sable-comparison/stable/target/release/sable-engine")],
        "release": [str(build / "skaks"), "--uci", "--no-polyglot"],
        "new": [str(build / "release/src/skaks"), "--uci", "--no-polyglot"],
        "tuned": [str(build.parent / "experiments/drive/skaks-tuned")],
    }["leaf" if variant else name]
    with chess.engine.SimpleEngine.popen_uci(
        cmd,
        env=dict(
            os.environ,
            SKAKS_UCI_LOG=os.devnull,
            SKAKS_UNIQUE_LEAF=str(int(variant)),
            SKAKS_DOUBLE_SINGULAR=str(int(name == "double")),
        ),
    ) as e:
        e.configure({"Threads": 1, "Hash": 32})
        rows = []
        for b in boards:
            infos = list(e.analysis(b, limit, game=object()))
            line = [i for i in infos if "seldepth" in i and "depth" in i]
            i = line[-1]
            if limit.depth and name in ("new", "unique"):
                key = b.fen()
                result = (i["score"], i["pv"], i["depth"], i["seldepth"])
                assert controls.setdefault(key, result) == result
            rows.append(
                (
                    i["depth"],
                    i["seldepth"],
                    max(j["seldepth"] for j in line),
                    i["nodes"],
                )
            )
        print(
            name,
            "mean depth, final sel, peak sel, nodes",
            list(map(statistics.mean, zip(*rows))),
            flush=True,
        )
        e.quit()
