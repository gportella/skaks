"""Check the real UCI stream on immediate mates of either color."""

import os
from pathlib import Path
import subprocess as sp
import chess

build = Path(__file__).resolve().parents[2] / "build"
for exe in ["budget/base", "release/src/skaks"]:
    with sp.Popen(
        [build / exe, "--uci", "--no-polyglot"],
        text=True,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
    ) as p:

        def request(cmd, stop):
            print(cmd, file=p.stdin, flush=True)
            out = []
            for line in p.stdout:
                out.append(line.split())
                if line.startswith(stop):
                    return out
            raise RuntimeError(cmd)

        request("uci", "uciok")
        request("setoption name Threads value 1\nisready", "readyok")
        for fen in ["7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "8/8/8/8/8/5kq1/8/7K b - - 0 1"]:
            for limit in ["nodes 12000", "depth 12", "movetime 50"]:
                request("ucinewgame\nisready", "readyok")
                lines = request(f"position fen {fen}\ngo {limit}", "bestmove")
                b = chess.Board(fen)
                b.push_uci(lines[-1][1])
                assert b.is_checkmate()
                info = [line for line in lines if line[:2] == ["info", "depth"]]
                last = info[-1]
                print(exe, limit, lines[-1][1], *last[1:12])
                if exe.startswith("release"):
                    assert last[2] == ("12" if limit == "depth 12" else "1")
                    assert all(0 < int(line[4]) < 12 for line in info)
        print("quit", file=p.stdin, flush=True)
