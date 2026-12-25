"""Train on parallel replay positions and compare on separate game positions."""

import json
import sys
import statistics as st
from contextlib import ExitStack
from pathlib import Path
import chess
from experiments.cuts.bench import engine, positions, run

with ExitStack() as stack:
    if sys.argv[1] == "train":
        p = engine(stack, "../profile/train/src/skaks", False)
        for line in (
            Path("experiments/parallel/positions.jsonl").read_text().splitlines()[::3]
        ):
            board = chess.Board()
            for move in json.loads(line)["moves"]:
                board.push_uci(move)
            run(p, board.fen(), "depth 9")
    else:
        engines = [engine(stack, "../" + path, False) for path in sys.argv[1:]]
        rows = []
        for i, fen in enumerate(positions()):
            order = engines if i % 2 == 0 else engines[::-1]
            data = {p: run(p, fen, "depth 9") for p in order}
            pair = [data[p] for p in engines]
            assert len({(r["move"], r["depths"][9]["nodes"]) for r in pair}) == 1
            rows.append(pair)
        print(len(rows), "positions", [sum(r["ms"] for r in col) for col in zip(*rows)])
        print("median speed ratio", st.median(a["ms"] / b["ms"] for a, b in rows))
        Path("build/profile/paired.json").write_text(json.dumps(rows))
