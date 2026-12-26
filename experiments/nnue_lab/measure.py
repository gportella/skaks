"""Measure network calls separately from alternating-order timing."""

import os
import json
import re
from contextlib import ExitStack
from pathlib import Path
from statistics import median
import subprocess as sp
import time
import sys
from experiments.cuts.bench import request
from experiments.tree.measure import positions

work = Path("build/nnue_lab")
fields = ["probes", "local", "shared", "pushes", "unused", "big", "small", "retry"]
options = {
    "base": {},
    "tt": {"LAB_SHARED": "1"},
    "early": {"LAB_THRESHOLD": "450"},
    "tiny": {"LAB_THRESHOLD": "-1"},
    "release": {},
    "keys": {"LAB_KEYS": "1"},
    "gravity": {"LAB_GRAVITY": "1"},
    "probcut": {"LAB_PROBCUT": "1"},
}
mode, n, d, reps, *names = sys.argv[1:]
assert mode in ("counts", "lab", "search")
prefix = f"{mode}-{n}-{d}"
rows = []
for r in range(int(reps)):
    with ExitStack() as stack:
        engines = {}
        for name in names:
            env = dict(os.environ, SKAKS_UCI_LOG=os.devnull)
            for key in [
                "LAB_KEYS",
                "LAB_GRAVITY",
                "LAB_PROBCUT",
                "LAB_SHARED",
                "LAB_THRESHOLD",
                "SKAKS_SEARCH_STATS",
                "SKAKS_SEARCH_STATS_PRINT",
                "SKAKS_ROOT_LMR",
                "SKAKS_QUIET_SCOUT",
            ]:
                env.pop(key, None)
            env.update(options[name])
            log = stack.enter_context((work / f"{prefix}-{name}-{r}.log").open("w"))
            binary = (
                work / mode if name != "release" else Path("build/release/src/skaks")
            )
            if mode == "search" and name != "release":
                binary = work / "search/lab"
            p = stack.enter_context(
                sp.Popen(
                    [binary, "--uci", "--no-polyglot"],
                    stdin=sp.PIPE,
                    stdout=sp.PIPE,
                    stderr=log,
                    text=True,
                    env=env,
                )
            )
            stack.callback(lambda proc=p: print("quit", file=proc.stdin, flush=True))
            request(p, "uci", "uciok")
            request(
                p,
                f"setoption name Threads value {n}\nsetoption name Hash value 128\nsetoption name Fast Root Search value true\nisready",
                "readyok",
            )
            engines[name] = p
        for i, fen in enumerate(positions):
            row = dict(i=i, r=r)
            off = (i + r) % len(names)
            for name in names[off:] + names[:off]:
                p = engines[name]
                request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
                t = time.perf_counter()
                lines = request(p, "go depth " + d, "bestmove")
                elapsed = time.perf_counter() - t
                line = next(
                    info
                    for info in reversed(lines)
                    if info.startswith("info depth " + d + " ")
                    and " pv " in info
                    and "bound" not in info
                )
                nodes = int(re.search(r"\bnodes (\d+)", line)[1])
                row[name] = dict(
                    nodes=nodes,
                    wall=elapsed,
                    nps=nodes / elapsed,
                    score=re.search(r"score (\S+ -?\d+)", line)[1],
                    pv=line.split(" pv ")[1],
                    move=lines[-1].split()[1],
                )
            if n == "1":
                for name in ("tt", "release"):
                    if name in row:
                        for k in ("nodes", "score", "pv", "move"):
                            assert row[name][k] == row["base"][k], (i, name, k, row)
            rows.append(row)
    for p in engines.values():
        assert p.returncode == 0
    (work / f"{prefix}.json").write_text(json.dumps(rows, indent=2))
    print("pass", r + 1, flush=True)
for name in names:
    if mode == "counts" and name != "release":
        pairs = []
        for r in range(int(reps)):
            data = (work / f"{prefix}-{name}-{r}.log").read_text()
            pairs.extend(
                [
                    list(map(int, s.split()))
                    for s in re.findall(r"\[eval-lab\] ([0-9 ]+)", data)
                ]
            )
        assert pairs and all(len(x) == len(fields) for x in pairs)
        counters = dict(zip(fields, map(sum, zip(*pairs))))
        c = counters
        assert (
            c["local"] + c["shared"] + c["big"] + c["small"] - c["retry"] == c["probes"]
        ), c
        print(name, counters, flush=True)
    if name != "base":
        ratios = {
            k: median(
                median(x[name][k] / x["base"][k] for x in rows if x["i"] == i)
                for i in range(len(positions))
            )
            for k in ["wall", "nps", "nodes"]
        }
        print(
            name,
            ratios,
            "changed",
            sum(x[name]["move"] != x["base"]["move"] for x in rows),
            flush=True,
        )
