"""Count first-move cutoffs, verifications and work through depth eight."""

import os
import re
import subprocess as sp
from collections import Counter
from pathlib import Path
from statistics import median
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
with (build / "drive/holdout.pgn").open() as stream:
    boards = [chess.pgn.read_game(stream).end().board() for _ in range(20)]

reference = []
for name in ["base", "deep", "audit", "iid_off", "prune_last", "early_scout", "all"]:
    binary = name if name in ("base", "deep") else "audit"
    with sp.Popen(
        [build / "budget" / binary, "--uci", "--no-polyglot"],
        text=True,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        env=dict(
            os.environ,
            SKAKS_UCI_LOG=os.devnull,
            SKAKS_SEARCH_STATS="1",
            SKAKS_SKIP_IID=str(int(name in ("iid_off", "all"))),
            SKAKS_PRUNE_LAST=str(int(name in ("prune_last", "all"))),
            SKAKS_EARLY_SCOUT=str(int(name in ("early_scout", "all"))),
            SKAKS_SEARCH_STATS_PRINT="1",
        ),
    ) as p:

        def request(cmd, stop):
            print(cmd, file=p.stdin, flush=True)
            out = []
            for line in p.stdout:
                out.append(line)
                if line.startswith(stop):
                    return out
            raise RuntimeError(cmd)

        request("uci", "uciok")
        request(
            "setoption name Threads value 1\nsetoption name Hash value 32\nisready",
            "readyok",
        )
        total = Counter()
        rows = []
        changes = 0
        for board in boards:
            request("ucinewgame\nisready", "readyok")
            lines = request(f"position fen {board.fen()}\ngo depth 8", "bestmove")
            stats = next(line for line in lines if line.startswith("[search-stats]"))
            total.update({k: int(v) for k, v in re.findall(r"(\w+)=(\d+)\b", stats)})
            costs = {}
            for line in lines:
                if m := re.match(r"info depth (\d+) .*? nodes (\d+) ", line):
                    costs[int(m[1])] = int(m[2])
            if name == "base":
                reference.append((lines[-1], costs))
            else:
                move, baseline = reference[len(rows)]
                changes += move != lines[-1]
                if name == "audit":
                    assert costs == baseline and move == lines[-1]
            rows.append([costs[i] for i in range(1, 9)])
        print("quit", file=p.stdin, flush=True)
        print(
            name,
            list(map(median, zip(*rows))),
            "changed",
            changes,
            "nodes",
            sum(row[-1] for row in rows),
            total,
            flush=True,
        )
