"""Fixed depth, alternating binary order. Input is a list of FENs."""

import chess.engine
import json
import os
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

depth = int(os.environ.get("DEPTH", "10"))
fens, output, *binaries = map(Path, sys.argv[1:])
env = {k: v for k, v in os.environ.items() if not k.startswith("SKAKS_")}
env["SKAKS_UCI_LOG"] = os.devnull
engines = []
data = [[] for _ in binaries]
try:
    for binary in binaries:
        e = chess.engine.SimpleEngine.popen_uci(
            [str(binary.resolve()), "--uci", "--no-polyglot"], env=env
        )
        e.configure(
            {"Threads": 1, "Hash": 128, "Fast Root Search": True, "SyzygyPath": ""}
        )
        engines.append(e)
    for i, fen in enumerate(fens.read_text().splitlines()):
        b = chess.Board(fen)
        for k in range(len(engines)):
            j = (i + k) % len(engines)
            e = engines[j]
            e.analyse(b, chess.engine.Limit(depth=1), game=object())
            start = perf_counter()
            a = e.play(b, chess.engine.Limit(depth=depth), info=chess.engine.INFO_ALL)
            elapsed = perf_counter() - start
            assert a.move in b.legal_moves and a.info["depth"] == depth
            data[j].append(
                dict(
                    move=a.move.uci(),
                    nodes=a.info["nodes"],
                    sel=a.info["seldepth"],
                    score=str(a.info["score"]),
                    time=elapsed,
                )
            )
finally:
    for e in engines:
        e.quit()
output.write_text(json.dumps(dict(zip(map(str, binaries), data))))
for name, sample in zip(binaries, data):
    print(
        name,
        len(sample),
        sum(x["nodes"] for x in sample),
        sum(x["time"] for x in sample),
        median(x["time"] / y["time"] for x, y in zip(sample, data[0])),
        sum(x["move"] != y["move"] for x, y in zip(sample, data[0])),
    )
