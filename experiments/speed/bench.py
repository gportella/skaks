"""Measure UCI time from go to each completed iteration, with cold search state."""

import csv
import os
import subprocess as sp
import sys
import time
import shutil
import chess.pgn
from pathlib import Path
from statistics import median

build = Path(__file__).resolve().parents[2] / "build"
work = build / "speed"
label, rounds, *names = sys.argv[1:]
depth = int(os.getenv("BENCH_DEPTH", "8"))
with (build / "drive/holdout.pgn").open() as f:
    boards = [chess.pgn.read_game(f).end().board().fen() for _ in range(20)]


def run(name, order, writer):
    cmd = [str(work / name), "--uci", "--no-polyglot"]
    if name in ("quick", "narrow", "both", "off"):
        cmd[0] = str(work / "early")
    if name == "stockfish":
        cmd = [shutil.which("stockfish")]
    if name == "release":
        cmd[0] = str(build / "release/src/skaks")
    with sp.Popen(
        cmd,
        text=True,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=None if name == "hits" else sp.DEVNULL,
        env=dict(
            os.environ,
            SKAKS_UCI_LOG=os.devnull,
            SKAKS_QUICK=str(int(name in ("quick", "both"))),
            SKAKS_NARROW=str(int(name in ("narrow", "both"))),
        ),
    ) as p:

        def request(cmd, stop):
            start = time.perf_counter_ns()
            print(cmd, file=p.stdin, flush=True)
            out = {}
            for line in p.stdout:
                elapsed = (time.perf_counter_ns() - start) / 1e6
                if line.startswith("info depth ") and " pv " in line:
                    a = line.split()
                    out.setdefault(
                        int(a[2]),
                        [
                            int(a[a.index("nodes") + 1]),
                            elapsed,
                            int(a[4]),
                            a[6],
                            a[7],
                            " ".join(a[a.index("pv") + 1 :]),
                        ],
                    )
                if line.startswith(stop):
                    return out
            raise RuntimeError(cmd)

        request("uci", "uciok")
        request(
            "setoption name Threads value 1\nsetoption name Hash value 32\nisready",
            "readyok",
        )
        request("position startpos\ngo depth 5", "bestmove")
        results = []
        for i in order:
            request("ucinewgame\nposition fen " + boards[i] + "\nisready", "readyok")
            info = request(f"go depth {depth}", "bestmove")
            assert depth in info
            for d, row in info.items():
                writer.writerow([r, name, i, d, *row])
            results.append(info)
        print("quit", file=p.stdin, flush=True)
        print(
            r,
            name,
            [
                (
                    d,
                    median(t[d][0] for t in results),
                    round(median(t[d][1] for t in results), 3),
                )
                for d in (1, 3, 5, 6, 8, 10)
                if d <= depth
            ],
            flush=True,
        )


with (work / (label + ".csv")).open("x") as out:
    writer = csv.writer(out)
    writer.writerow(
        [
            "round",
            "name",
            "position",
            "depth",
            "nodes",
            "ms",
            "sel",
            "unit",
            "score",
            "pv",
        ]
    )
    for r in range(int(rounds)):
        order = list(range(20))
        if r % 2:
            order.reverse()
        for name in names[:: 1 if r % 2 == 0 else -1]:
            run(name, order, writer)
            out.flush()
