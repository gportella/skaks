"""Interleave root search and split search at equal wall time."""

import json
import re
import time
from statistics import median
from pathlib import Path
from contextlib import ExitStack
from experiments.cuts.bench import engine, request, positions
import chess

with ExitStack() as stack:
    engines = {
        name: engine(stack, path, False)
        for name, path in [
            ("pool", "../learning/split"),
            ("root", "../learning/root"),
        ]
    }
    rows = []
    for threads in (1, 4, 8, 12):
        for p in engines.values():
            request(
                p,
                f"setoption name Threads value {threads}\nsetoption name Hash value 128\nisready",
                "readyok",
            )
        for i, fen in enumerate(list(positions())[:12]):
            for name in list(engines) if i % 2 == 0 else list(engines)[::-1]:
                p = engines[name]
                request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
                start = time.perf_counter()
                lines = request(p, "go movetime 500", "bestmove")
                seconds = time.perf_counter() - start
                move = lines[-1].split()[1]
                assert chess.Move.from_uci(move) in chess.Board(fen).legal_moves
                info = [
                    line
                    for line in lines
                    if line.startswith("info depth ") and " nodes " in line
                ][-1]
                data = {
                    k: int(v)
                    for k, v in re.findall(r"\b(depth|nodes|time) (\d+)", info)
                }
                rows.append(
                    dict(
                        name=name,
                        threads=threads,
                        fen=fen,
                        move=move,
                        seconds=seconds,
                        mnps=data["nodes"] / seconds / 1e6,
                        **data,
                    )
                )
        for name in engines:
            group = [r for r in rows if r["name"] == name and r["threads"] == threads]
            print(
                threads,
                name,
                {
                    k: round(median(r[k] for r in group), 3)
                    for k in ("mnps", "depth", "seconds")
                },
                flush=True,
            )
        Path("build/profile/scale.json").write_text(json.dumps(rows, indent=2))
