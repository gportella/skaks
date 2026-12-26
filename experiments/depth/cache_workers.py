"""Alternate cache sizes at fixed depth. Fixed-node mode forces one thread."""

import json
import os
import time
import sys
from contextlib import ExitStack
from pathlib import Path
from statistics import median

import chess.engine

shared = "--shared" in sys.argv
work = Path("build/stride" if shared else "build/campaign")
paths = (
    {"control": "base", "cache": "shared"}
    if shared
    else {"control": "control", "cache": "cache"}
)
positions = Path(__file__).with_name("positions.fen").read_text().splitlines()
for threads, depth, repeats in (
    [(1, 12, 1), (8, 14, 4)] if shared else [(1, 10, 1), (8, 13, 4)]
):
    rows = []
    with ExitStack() as stack:
        for r in range(repeats):
            # Keep the original campaign's warm workers across passes.
            if r == 0 or shared:
                stack.close()
                engines = {}
                for name in ("control", "cache"):
                    engine = stack.enter_context(
                        chess.engine.SimpleEngine.popen_uci(
                            [str(work / paths[name]), "--uci", "--no-polyglot"],
                            env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
                        )
                    )
                    engine.configure(
                        {"Threads": threads, "Hash": 128, "Fast Root Search": True}
                    )
                    engine.analyse(chess.Board(), chess.engine.Limit(depth=9))
                    engines[name] = engine
            for i, fen in enumerate(positions):
                order = list(engines)
                if (r + i) % 2:
                    order.reverse()
                pair = {}
                for name in order:
                    board = chess.Board(fen)
                    start = time.monotonic()
                    info = engines[name].analyse(
                        board, chess.engine.Limit(depth=depth), game=object()
                    )
                    assert info["depth"] == depth
                    pair[name] = dict(
                        wall=time.monotonic() - start,
                        time=info["time"],
                        nodes=info["nodes"],
                        nps=info["nps"],
                        score=str(info["score"]),
                        pv=[m.uci() for m in info["pv"]],
                    )
                if threads == 1:
                    for key in ["score", "pv", "nodes"]:
                        assert pair["control"][key] == pair["cache"][key], (i, key)
                rows.append(dict(i=i, r=r, **pair))
            (work / f"cache-{threads}.json").write_text(json.dumps(rows, indent=2))
            print(threads, "threads, pass", r + 1, flush=True)
    for k in ["time", "wall", "nps", "nodes"]:
        ratios = [
            median(p["cache"][k] / p["control"][k] for p in rows if p["i"] == i)
            for i in range(len(positions))
        ]
        print(k, median(ratios), "below 1", sum(x < 1 for x in ratios), flush=True)
