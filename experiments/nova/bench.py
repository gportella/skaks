"""Interleaved single-worker UCI measurements on a supplied file of FENs."""

from pathlib import Path
import chess.engine
import json
import os
import sys
import time
from statistics import median, mean

ref, nova, fens, out = map(Path, sys.argv[1:])
boards = [chess.Board(line) for line in fens.read_text().splitlines() if line.strip()]
env = {k: v for k, v in os.environ.items() if not k.startswith("SKAKS_")}
env["SKAKS_UCI_LOG"] = os.devnull
engines = []
try:
    for binary in (ref, nova):
        e = chess.engine.SimpleEngine.popen_uci(
            [str(binary.resolve()), "--uci", "--no-polyglot"], env=env
        )
        engines.append(e)
        e.configure(
            {"Threads": 1, "Hash": 128, "Fast Root Search": True, "SyzygyPath": ""}
        )
    results = {}
    for tag, limit in [
        ("depth10", chess.engine.Limit(depth=10)),
        ("clock", chess.engine.Limit(time=0.2)),
    ]:
        pairs = []
        for i, b in enumerate(boards):
            pair = [None, None]
            for j in (i % 2, 1 - i % 2):
                e = engines[j]
                # Clear the hash table outside the timed interval.
                e.analyse(b, chess.engine.Limit(depth=1), game=object())
                t = time.perf_counter()
                a = e.play(b, limit, info=chess.engine.INFO_ALL)
                dt = time.perf_counter() - t
                assert a.move in b.legal_moves
                info = a.info
                pair[j] = dict(
                    time=dt,
                    depth=info["depth"],
                    sel=info["seldepth"],
                    move=a.move.uci(),
                    nodes=info["nodes"],
                )
            pairs.append(pair)
        results[tag] = pairs
        print(
            tag,
            len(pairs),
            "mean depths",
            *[mean(p[j]["depth"] for p in pairs) for j in range(2)],
            "time ratio",
            median(b["time"] / a["time"] for a, b in pairs),
            "total seconds",
            *[sum(p[j]["time"] for p in pairs) for j in range(2)],
            "different moves",
            sum(a["move"] != b["move"] for a, b in pairs),
            flush=True,
        )
        out.write_text(json.dumps(results, indent=2))
finally:
    for e in engines:
        e.quit()
