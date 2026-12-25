"""Measure depth and growth on 20 identical cold book exits."""

import chess.engine
import chess.pgn
import os
from pathlib import Path
from statistics import median, mean
import sys

build = Path(__file__).resolve().parents[2] / "build"
with (build / "drive/holdout.pgn").open() as stream:
    boards = [chess.pgn.read_game(stream).end().board() for _ in range(20)]

for name, switches in {
    "base": "000",
    "order": "100",
    "reduce": "101",
    "scout": "110",
    "deep": "111",
    "sable": "000",
    "audit": "000",
}.items():
    if len(sys.argv) > 2 and name not in sys.argv[2:]:
        continue
    exe = build / "budget" / (name if name in ("base", "audit") else "deep")
    cmd = [str(exe), "--uci", "--no-polyglot"]
    if name == "sable":
        cmd = [str(build / "sable-comparison/stable/target/release/sable-engine")]
    env = dict(
        os.environ,
        SKAKS_UCI_LOG=os.devnull,
        SKAKS_ROOT_ORDER=switches[0],
        SKAKS_DEEP_SCOUT=switches[1],
        SKAKS_DEEP_REDUCE=switches[2],
        SKAKS_SKIP_IID=str(int(name == "audit")),
        SKAKS_EARLY_SCOUT=str(int(name == "audit")),
        SKAKS_PRUNE_LAST=str(int(name == "audit")),
    )
    with chess.engine.SimpleEngine.popen_uci(cmd, env=env, timeout=90) as engine:
        engine.configure({"Threads": 1, "Hash": 32})
        rows = []
        for board in boards:
            stream = list(
                engine.analysis(
                    board, chess.engine.Limit(nodes=int(sys.argv[1])), game=object()
                )
            )
            line = [
                r for r in stream if "depth" in r and "nodes" in r and "seldepth" in r
            ]
            last = line[-1]
            costs = {}
            for r in line:
                costs.setdefault(r["depth"], r["nodes"])
            rows.append((last["depth"], last["seldepth"], costs.get(8), costs.get(6)))
        d, sel, n8, n6 = zip(*rows)
        valid = [(a, b) for a, b in zip(n8, n6) if a and b]
        print(
            name,
            "depth/sel",
            mean(d),
            mean(sel),
            "depth24",
            sum(x >= 24 for x in d),
            "sel24",
            sum(x >= 24 for x in sel),
            "reached 8",
            len(valid),
            "median nodes8/growth6-8",
            median(a for a, b in valid) if valid else "-",
            round(median((a / b) ** 0.5 for a, b in valid), 2) if valid else "-",
            flush=True,
        )
        engine.quit()
