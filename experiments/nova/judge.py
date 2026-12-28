"""Use an independent engine to assess the played move and replay alternatives."""

import json
from pathlib import Path
import sys
import chess.engine

source, out, exe = sys.argv[1:]
data = json.loads(Path(source).read_text())
with chess.engine.SimpleEngine.popen_uci(exe) as e:
    print(e.id, flush=True)
    e.configure({"Threads": 1, "Hash": 128})
    for row in data:
        b = chess.Board(row["fen"])
        best = e.play(b, chess.engine.Limit(nodes=250000), game=object()).move.uci()
        row["teacher"] = best
        candidates = {best, row["move"], *row["ref"], *row["trial"]}
        values = {}
        for move in sorted(candidates):
            x = b.copy()
            x.push_uci(move)
            if x.is_game_over():
                score = 10000 if x.is_checkmate() else 0
            else:
                info = e.analyse(x, chess.engine.Limit(nodes=150000), game=object())
                score = info["score"].pov(b.turn).score(mate_score=10000)
            values[move] = score
        row["values"] = values
        Path(out).write_text(json.dumps(data, indent=2))
for name in ["move", "ref", "trial"]:
    for i in [0] if name == "move" else [0, 1, 2]:
        gaps = [
            max(r["values"].values())
            - r["values"][r[name] if name == "move" else r[name][i]]
            for r in data
        ]
        print(
            name,
            i,
            "within 20",
            sum(g <= 20 for g in gaps),
            "loss >=100",
            sum(g >= 100 for g in gaps),
            "mean capped at 300",
            round(sum(min(g, 300) for g in gaps) / len(gaps), 1),
        )
