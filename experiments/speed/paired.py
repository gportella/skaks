"""Interleave engines on identical positions and compare complete UCI iterations."""

import csv
import os
import subprocess as sp
import sys
import time
import random
import chess.pgn
from pathlib import Path
from statistics import median
from contextlib import ExitStack

build = Path(__file__).resolve().parents[2] / "build"
work = build / "speed"
label, candidate, rounds = sys.argv[1:]


def run(p, cmd, stop):
    t = time.perf_counter_ns()
    print(cmd, file=p.stdin, flush=True)
    rows = []
    for line in p.stdout:
        ms = (time.perf_counter_ns() - t) / 1e6
        if line.startswith("info depth ") and " pv " in line:
            a = line.split()
            rows.append((a[:8], a[a.index("nodes") + 1], a[a.index("pv") + 1 :], ms))
        if line.startswith(stop):
            return rows, line
    raise RuntimeError(cmd)


with (build / "drive/holdout.pgn").open() as f:
    boards = [chess.pgn.read_game(f).end().board().fen() for _ in range(40)]
with (work / (label + ".csv")).open("x") as out, ExitStack() as stack:
    writer = csv.writer(out)
    writer.writerow(["round", "position", "depth", "nodes", "base", "trial"])
    engines = []
    for name in ["base", candidate]:
        exe = build / "release/src/skaks" if name == "release" else work / name
        p = stack.enter_context(
            sp.Popen(
                [exe, "--uci", "--no-polyglot"],
                text=True,
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                stderr=sp.DEVNULL,
                env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
            )
        )
        run(p, "uci", "uciok")
        run(
            p,
            "setoption name Threads value 1\nsetoption name Hash value 32\nisready",
            "readyok",
        )
        run(p, "position startpos\ngo depth 6", "bestmove")
        engines.append(p)
    for r in range(int(rounds)):
        order = list(range(len(boards)))
        random.Random(919 + r).shuffle(order)
        ratios = []
        for i in order:
            sample = {}
            for j in [1, 0] if (i + r) % 2 else [0, 1]:
                p = engines[j]
                run(p, "ucinewgame\nposition fen " + boards[i] + "\nisready", "readyok")
                sample[j] = run(p, "go depth 8", "bestmove")
            base, m = sample[0]
            trial, n = sample[1]
            assert m == n and len(base) >= 8
            for k, (b, c) in enumerate(zip(base, trial, strict=True)):
                assert b[:3] == c[:3], (i, k, b, c)
                if k < 8:
                    assert int(b[0][2]) == k + 1
                    writer.writerow([r, i, k + 1, b[1], b[3], c[3]])
            ratios.append(trial[7][3] / base[7][3])
        out.flush()
        print(r, median(ratios), flush=True)
    for p in engines:
        print("quit", file=p.stdin, flush=True)
