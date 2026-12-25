"""Measure pruning on a fixed sample with known mate distance."""

import csv
import json
import os
from pathlib import Path
import random
import chess.engine

root = Path(__file__).resolve().parents[2]
work = root / "build/drive"
with (root / "validation_puzzles/puzzles.csv").open() as f:
    rows = list(csv.DictReader(f))
random.Random(1837).shuffle(rows)
cases = []
for distance in (2, 3):
    chosen = [row for row in rows if f"mateIn{distance}" in row["Themes"].split()][:30]
    assert len(chosen) == 30
    for row in chosen:
        b = chess.Board(row["FEN"])
        first, answer, *rest = row["Moves"].split()
        b.push_uci(first)
        cases.append((row["PuzzleId"], b, answer, distance))
for path in (work / "before-mate-distance", root / "build/release/src/skaks"):
    with chess.engine.SimpleEngine.popen_uci(
        [str(path), "--uci", "--no-polyglot"],
        env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
    ) as engine:
        engine.configure({"Threads": 1, "Hash": 32})
        result = []
        for ident, b, answer, distance in cases:
            info = engine.analyse(b, chess.engine.Limit(depth=5), game=object())
            move = info["pv"][0]
            assert move in b.legal_moves
            result.append(
                dict(
                    id=ident,
                    expected=answer,
                    choice=move.uci(),
                    distance=distance,
                    mate=info["score"].relative.mate(),
                    nodes=info["nodes"],
                )
            )
        for distance in (2, 3):
            run = [r for r in result if r["distance"] == distance]
            print(
                path.name,
                distance,
                len(run),
                sum(r["expected"] == r["choice"] for r in run),
                sum(r["mate"] == distance for r in run),
                sum(r["nodes"] for r in run),
                flush=True,
            )
        (work / f"{path.name}-mates.json").write_text(json.dumps(result))
        engine.quit()
