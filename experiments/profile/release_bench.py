"""Interleave release and PGO twice, then check performance at Ponder settings."""

from contextlib import ExitStack
from pathlib import Path
import json
from statistics import median
import time
import re
import chess
from experiments.cuts.bench import engine, positions, request, run

fens = list(positions())
assert len(fens) == 100
with ExitStack() as stack:
    pair = [
        engine(stack, "../" + s + "/src/skaks", False)
        for s in ("release", "profile/use")
    ]
    rows = []
    for i, fen in enumerate(fens):
        times = [[], []]
        signatures = set()
        for order in (range(2), reversed(range(2))):
            for j in order:
                idx = (i + j) % 2
                r = run(pair[idx], fen, "depth 9")
                signatures.add((r["move"], r["depths"][9]["nodes"]))
                times[idx].append(r["ms"])
        assert len(signatures) == 1, fen
        rows.append((fen, *next(iter(signatures)), *map(sum, times)))
    Path("build/profile/release-timing.json").write_text(json.dumps(rows))
    print(
        "depth 9 ms",
        sum(r[-2] for r in rows),
        sum(r[-1] for r in rows),
        "median paired speed ratio",
        median(r[-2] / r[-1] for r in rows),
        flush=True,
    )
    for p in pair:
        request(
            p,
            "setoption name Threads value 8\nsetoption name Hash value 128\nisready",
            "readyok",
        )
    samples = [[], []]
    for i, fen in enumerate(fens[:24]):
        for j in range(2):
            idx = (i + j) % 2
            p = pair[idx]
            request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
            start = time.perf_counter()
            lines = request(p, "go movetime 250", "bestmove")
            seconds = time.perf_counter() - start
            assert (
                chess.Move.from_uci(lines[-1].split()[1])
                in chess.Board(fen).legal_moves
            )
            info = next(
                s
                for s in reversed(lines)
                if s.startswith("info depth ") and " nodes " in s
            )
            data = dict(re.findall(r"\b(depth|nodes) (\d+)", info))
            samples[idx].append((int(data["nodes"]) / seconds, int(data["depth"])))
    print(
        "8-thread median NPS and depth", [list(map(median, zip(*s))) for s in samples]
    )
    Path("build/profile/release-parallel.json").write_text(json.dumps(samples))
