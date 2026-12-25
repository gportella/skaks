"""Measure incomplete iteration cost from UCI reports on real game positions."""

import os
from pathlib import Path
import subprocess as sp
from statistics import median
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
with sp.Popen(
    [build / "budget/save", "--uci", "--no-polyglot"],
    env=dict(os.environ, SKAKS_UCI_LOG=os.devnull, SKAKS_TRACE_SAVE="1"),
    stdin=sp.PIPE,
    stdout=sp.PIPE,
    stderr=sp.STDOUT,
    text=True,
) as proc:

    def request(cmd, stop):
        print(cmd, file=proc.stdin, flush=True)
        lines = []
        for line in proc.stdout:
            lines.append(line.split())
            if line.startswith(stop):
                return lines
        raise RuntimeError(cmd)

    request("uci", "uciok")
    request(
        "setoption name Threads value 1\nsetoption name Hash value 32\nisready",
        "readyok",
    )
    with (build / "drive/combined-sable/games.pgn").open() as stream:
        samples = []
        while g := chess.pgn.read_game(stream):
            assert not g.errors
            ply = (
                16
                + (g.headers["White"] != "Skaks")
                + 2 * (int(g.headers["Round"]) % 31)
            )
            line = list(g.mainline())
            if ply < len(line):
                samples.append(line[ply - 1].board().fen())
    for limit in [12000, 60000]:
        changes = 0
        data = []
        for fen in samples:
            request("ucinewgame\nisready", "readyok")
            lines = request(f"position fen {fen}\ngo nodes {limit}", "bestmove")
            info = [
                line
                for line in lines
                if line[:2] == ["info", "depth"] and "nodes" in line
            ]
            if len(info) < 3:
                continue
            used = [int(line[line.index("nodes") + 1]) for line in info]
            if used[-1] != limit or used[-2] > limit or info[-1][2] != info[-2][2]:
                continue
            changes += any(line and line[0] == "[save]" for line in lines)
            data.append(
                (
                    (limit - used[-2]) / limit,
                    int(info[-2][2]),
                    used[-2] / max(1, used[-3]),
                )
            )
        print(
            limit,
            len(samples),
            len(data),
            changes,
            list(map(median, zip(*data))),
            flush=True,
        )
    print("quit", file=proc.stdin, flush=True)
