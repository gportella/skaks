"""One worker, alternating order, cleared TT and histories. Check the full PV."""

import json
from pathlib import Path
from statistics import median
import sys
import time
from contextlib import ExitStack
from experiments.cuts.bench import engine, request, positions
from experiments.tree.measure import positions as design
import re

work = Path("build/cpuprofile")
tag, depth, repeats, *variants = sys.argv[1:]
names = ["reference", *variants]
fens = (
    design if tag.startswith("screen") else [f for f in positions() if f not in design]
)
assert len(fens) in (20, 80)
rows = []
for r in range(int(repeats)):
    with ExitStack() as stack:
        engines = {
            name: engine(stack, str((work / name).resolve()), False) for name in names
        }
        for i, fen in enumerate(fens):
            row = dict(fen=fen, r=r)
            signature = None
            offset = (r + i) % len(names)
            for name in names[offset:] + names[:offset]:
                p = engines[name]
                request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
                t = time.perf_counter()
                lines = request(p, "go depth " + depth, "bestmove")
                elapsed = time.perf_counter() - t
                line = next(
                    info
                    for info in reversed(lines)
                    if info.startswith("info depth " + depth + " ")
                    and " pv " in info
                    and "bound" not in info
                )
                nodes = int(re.search(r"\bnodes (\d+)", line)[1])
                got = [
                    nodes,
                    re.search(r"score (\S+ -?\d+)", line)[1],
                    line.split(" pv ")[1],
                    lines[-1],
                ]
                if signature is not None:
                    assert got == signature, (name, fen, got, signature)
                signature = got
                row[name] = elapsed
            row["search"] = signature
            rows.append(row)
    (work / (tag + ".json")).write_text(json.dumps(rows, indent=2))
    for name in variants:
        ratios = [
            sum(row[name] for row in rows if row["fen"] == f)
            / sum(row["reference"] for row in rows if row["fen"] == f)
            for f in fens
        ]
        print(
            r + 1,
            name,
            "median time ratio",
            median(ratios),
            "faster",
            sum(x < 1 for x in ratios),
            "total time ratio",
            sum(row[name] for row in rows) / sum(row["reference"] for row in rows),
            flush=True,
        )
