"""Rescore differing choices from the two fixed-node replays."""

import json
from pathlib import Path
import statistics
import sys
import chess.engine

work = Path(__file__).resolve().parents[2] / "build/chase"
cases = [
    row
    for row in map(json.loads, (work / "losses.jsonl").read_text().splitlines())
    if row["loss"] >= 50
]
with chess.engine.SimpleEngine.popen_uci(sys.argv[1]) as engine:
    engine.configure({"Threads": 1, "Hash": 32})
    print(engine.id)
    for budget in (60000, 240000):
        old, new = [
            json.loads((work / f"{label}-{budget}.json").read_text())
            for label in ("release", sys.argv[2] if len(sys.argv) > 2 else "tuned")
        ]
        changes = []
        for pos, a, b in zip(cases, old, new, strict=True):
            assert pos["game"] == a["game"] == b["game"]
            if a["choice"] == b["choice"]:
                changes.append(0)
                continue
            board = chess.Board()
            for move in pos["moves"]:
                board.push_uci(move)
            scores = []
            for move in (a["choice"], b["choice"]):
                board.push_uci(move)
                info = engine.analyse(
                    board, chess.engine.Limit(nodes=120000), game=object()
                )
                scores.append(info["score"].pov(not board.turn).score(mate_score=10000))
                board.pop()
            changes.append(scores[1] - scores[0])
            print(budget, pos["game"], a["choice"], b["choice"], scores, changes[-1])
        print(
            budget,
            "mean cp",
            statistics.mean(changes),
            "better/worse by >=50",
            sum(v >= 50 for v in changes),
            sum(v <= -50 for v in changes),
            flush=True,
        )
    engine.quit()
