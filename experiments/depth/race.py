"""Interleave depth-18 searches under a shared wall-clock ceiling per position."""

import json
import os
import re
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from threading import Timer

import chess

from experiments.cuts.bench import engine, request

work = Path("build/depth")
work.mkdir(exist_ok=True)
fixed = os.getenv("SKAKS_RACE_FIXED")
nodes = int(os.getenv("SKAKS_RACE_NODES", "0"))
assert not (fixed and nodes)
ceiling = 300 if nodes else float(fixed or "3.5")
go = f"go nodes {nodes}" if nodes else ("go infinite" if fixed else "go depth 18")
modes = {
    "base": [],
    "quiet": ["QUIET_SCOUT"],
    "lmr": ["ROOT_LMR"],
    "both": ["ROOT_LMR", "QUIET_SCOUT"],
}
label, offset, count, *names = sys.argv[1:]
positions = Path(__file__).with_name("positions.fen").read_text().splitlines()
sample = positions[int(offset) : int(offset) + int(count)]
assert len(sample) == int(count)
binary = Path(os.getenv("SKAKS_BINARY", "build/ponder/releases/0.23.0/skaks")).resolve()
with ExitStack() as stack:
    engines = {}
    for name in names:
        for var in {f for flags in modes.values() for f in flags}:
            os.environ.pop("SKAKS_" + var, None)
        for flag in modes[name]:
            os.environ["SKAKS_" + flag] = "1"
        p = engine(stack, binary, False)
        request(
            p,
            f"setoption name Threads value {1 if nodes else 8}\nsetoption name Hash value 128\nisready",
            "readyok",
        )
        engines[name] = p
    rows = []
    for i, fen in enumerate(sample):
        k = i % len(names)
        for name in names[k:] + names[:k]:
            p = engines[name]
            request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
            timer = Timer(ceiling, lambda: print("stop", file=p.stdin, flush=True))
            start = time.monotonic()
            timer.start()
            try:
                lines = request(p, go, "bestmove")
            finally:
                timer.cancel()
                timer.join()
            seconds = time.monotonic() - start
            move = lines[-1].split()[1]
            assert chess.Move.from_uci(move) in chess.Board(fen).legal_moves
            times = {}
            info = None
            for line in lines:
                if not line.startswith("info depth ") or "bound" in line:
                    continue
                info = {
                    k: int(v)
                    for k, v in re.findall(r"\b(depth|time|nodes|seldepth) (\d+)", line)
                }
                times.setdefault(info["depth"], info["time"])
            assert info, lines
            if nodes:
                assert info["nodes"] == nodes, info
            rows.append(
                dict(
                    name=name, fen=fen, move=move, times=times, seconds=seconds, **info
                )
            )
            print(i, name, info["depth"], times.get(17), times.get(18), flush=True)
            (work / (label + ".json")).write_text(json.dumps(rows, indent=2))
    for name in names:
        group = [r for r in rows if r["name"] == name]
        if nodes:
            print(name, "median depth", median(r["depth"] for r in group))
            continue
        print(
            name,
            "median depth",
            median(r["depth"] for r in group),
            "reached 17/18",
            *[sum(d in r["times"] for r in group) for d in (17, 18)],
            "capped median ms",
            *[
                median(r["times"].get(d, int(1000 * ceiling)) for r in group)
                for d in (17, 18)
            ],
        )
