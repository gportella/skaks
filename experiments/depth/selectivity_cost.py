"""Measure changes in the tree on 20 cold, fixed-depth searches per variant."""
import json
import os
from contextlib import ExitStack
from pathlib import Path
from statistics import median

import chess.engine

work = Path("build/selectivity")
positions = Path(__file__).with_name("positions.fen").read_text().splitlines()
rows = []
with ExitStack() as stack:
    engines = {}
    for name in ("control", "root", "quietsee", "adaptive"):
        engine = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
            [str(work / name), "--uci", "--no-polyglot"],
            env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
        ))
        engine.configure({"Threads": 1, "Hash": 128, "Fast Root Search": True})
        engines[name] = engine
    for i, fen in enumerate(positions):
        names = list(engines)
        offset = i % len(names)
        row = {}
        for name in names[offset:] + names[:offset]:
            b = chess.Board(fen)
            info = engines[name].analyse(b, chess.engine.Limit(depth=11), game=object())
            assert info["depth"] == 11 and info["pv"][0] in b.legal_moves
            row[name] = dict(nodes=info["nodes"], move=info["pv"][0].uci(),
                             score=str(info["score"]), ms=round(1000 * info["time"]))
        rows.append(row)
        (work / "positions.json").write_text(json.dumps(rows, indent=2))
for name in engines:
    ratios = [r[name]["nodes"] / r["control"]["nodes"] for r in rows]
    print(name, "median node ratio", round(median(ratios), 3),
          "fewer nodes", sum(x < 1 for x in ratios),
          "changed moves", sum(r[name]["move"] != r["control"]["move"] for r in rows))
