"""Interleaved single-thread fixed-depth trials with cold hash tables."""

import json
import os
import time
from contextlib import ExitStack
from pathlib import Path
from statistics import median

import chess.engine

work = Path("build/depth")
positions = Path(__file__).with_name("positions.fen").read_text().splitlines()
paths = {
    "base": "build/release/src/skaks",
    "pvs": work / "pvs",
    "cache": work / "cache",
    "sable": "build/sable-comparison/stable/target/release/sable-engine",
}
rows = []
with ExitStack() as stack:
    engines = {}
    for name, binary in paths.items():
        cmd = [str(binary)]
        if name != "sable":
            cmd += ["--uci", "--no-polyglot"]
        engine = stack.enter_context(
            chess.engine.SimpleEngine.popen_uci(
                cmd, env=dict(os.environ, SKAKS_UCI_LOG=os.devnull)
            )
        )
        opts = {"Threads": 1, "Hash": 128}
        if name != "sable":
            opts["Fast Root Search"] = True
        engine.configure(opts)
        engine.analyse(chess.Board(), chess.engine.Limit(depth=7))
        engines[name] = engine
    for r in range(3):
        for i, fen in enumerate(positions):
            order = ["base", "cache", "pvs"]
            k = (i + r) % 3
            order = order[k:] + order[:k]
            if not r:
                order.append("sable")
            for name in order:
                e = engines[name]
                board = chess.Board(fen)
                d = 8 if name == "sable" else 10
                t = time.perf_counter()
                with e.analysis(
                    board, chess.engine.Limit(depth=d), game=object()
                ) as analysis:
                    for info in analysis:
                        if (
                            info.get("depth") not in (8, 10)
                            or not info.get("pv")
                            or info.get("upperbound")
                            or info.get("lowerbound")
                        ):
                            continue
                        entry = dict(
                            name=name,
                            r=r,
                            i=i,
                            d=info["depth"],
                            nodes=info["nodes"],
                            ms=1000 * info["time"],
                            score=str(info["score"].relative),
                            pv=board.variation_san(info["pv"]),
                            wall=1000 * (time.perf_counter() - t),
                        )
                        if rows and (
                            rows[-1]["name"],
                            rows[-1]["d"],
                            rows[-1]["i"],
                        ) == (name, entry["d"], i):
                            rows.pop()
                        rows.append(entry)
                assert rows[-1]["d"] == d and rows[-1]["name"] == name
            (work / "compare.json").write_text(json.dumps(rows, indent=2))
        print("round", r, flush=True)
for d in [8, 10]:
    data = {
        name: {(x["i"], x["r"]): x for x in rows if x["name"] == name and x["d"] == d}
        for name in paths
    }
    for name, g in data.items():
        if not g:
            continue
        print(
            name,
            d,
            len(g),
            "median nodes",
            median(x["nodes"] for x in g.values()),
            "median ms",
            median(x["ms"] for x in g.values()),
        )
        if name == "cache":
            assert len(g) == len(data["base"]) == 60
            for key, x in g.items():
                assert all(
                    x[col] == data["base"][key][col] for col in ["score", "pv", "nodes"]
                ), (key, x, data["base"][key])
        if name in ["cache", "pvs"]:
            for col in ["nodes", "ms"]:
                ratios = [
                    median(
                        g[i, r][col] / max(1, data["base"][i, r][col]) for r in range(3)
                    )
                    for i in range(len(positions))
                ]
                print(
                    col,
                    "median ratio",
                    median(ratios),
                    "improved",
                    sum(x < 1 for x in ratios),
                )
