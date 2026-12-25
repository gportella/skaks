"""Measure move changes from the deployed update on fresh development rows."""

from pathlib import Path
from contextlib import ExitStack
from collections import Counter
import os
import json
import chess.engine

root = Path(__file__).resolve().parents[2]
data = root / "validation_puzzles/engine_lab/expanded/dev.jsonl"
rows = list(map(json.loads, data.read_text().splitlines()))[49:209]
assert len(rows) == 160
with ExitStack() as stack:
    engines = []
    for path in ("build/skaks", "build/release/src/skaks"):
        e = stack.enter_context(
            chess.engine.SimpleEngine.popen_uci(
                [str(root / path), "--uci", "--no-polyglot"],
                env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
            )
        )
        stack.callback(e.quit)
        e.configure({"Threads": 1, "Hash": 32})
        engines.append(e)
    for budget in (12000, 60000):
        counts = Counter()
        for row in rows:
            board = chess.Board(row["fen"])
            choices = [
                e.play(board, chess.engine.Limit(nodes=budget), game=object()).move
                for e in engines
            ]
            assert all(m in board.legal_moves for m in choices)
            best = row["confirmation"]["pv"][0]
            key = tuple(m.uci() == best for m in choices)
            counts[key] += 1
            if key[0] != key[1]:
                print(
                    budget,
                    row["id"],
                    [board.san(m) for m in choices],
                    key,
                    row["confirmation"]["scores"],
                    row["kind"],
                    flush=True,
                )
        print(budget, counts, flush=True)
