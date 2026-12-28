"""Time-limited spot check on previously verified Stockfish/Obsidian positions."""

import chess.engine
import json
import os
from pathlib import Path
import sys

ref, nova, folder, output = map(Path, sys.argv[1:])
cases = {}
for path in sorted(folder.glob("verified*.jsonl")):
    for row in map(json.loads, path.read_text().splitlines()):
        moves = {
            row[source]["pv"][0] for source in ("stockfish", "obsidian", "confirmation")
        }
        if len(moves) == 1:
            cases[row["fen"]] = moves.pop()
assert cases
env = {k: v for k, v in os.environ.items() if not k.startswith("SKAKS_")}
env["SKAKS_UCI_LOG"] = os.devnull
engines = []
rows = []
try:
    for path in (ref, nova):
        e = chess.engine.SimpleEngine.popen_uci(
            [str(path.resolve()), "--uci", "--no-polyglot"], env=env
        )
        engines.append(e)
        e.configure(
            {"Threads": 1, "Hash": 128, "Fast Root Search": True, "SyzygyPath": ""}
        )
    for i, (fen, goal) in enumerate(cases.items()):
        b = chess.Board(fen)
        assert chess.Move.from_uci(goal) in b.legal_moves
        moves = [None, None]
        for j in (i % 2, 1 - i % 2):
            a = engines[j].play(b, chess.engine.Limit(time=0.1), game=object())
            assert a.move in b.legal_moves
            moves[j] = a.move.uci()
        rows.append((fen, goal, *moves))
    output.write_text(json.dumps(rows, indent=2))
    print(
        "cases",
        len(rows),
        "release",
        sum(g == r for _, g, r, n in rows),
        "nova",
        sum(g == n for _, g, r, n in rows),
    )
finally:
    for e in engines:
        e.quit()
