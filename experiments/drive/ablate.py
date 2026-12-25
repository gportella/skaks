"""Remove one change at a time in the tactical regression from round 42."""

import json
import os
from pathlib import Path
import chess.engine

build = Path(__file__).resolve().parents[2] / "build"
case = next(
    r
    for r in map(json.loads, (build / "chase/losses.jsonl").read_text().splitlines())
    if r["game"] == "42" and r["ply"] == 54
)
b = chess.Board()
for move in case["moves"]:
    b.push_uci(move)
assert b.fen() == case["fen"]
tuned = json.loads((build / "drive/plans.json").read_text())["tuned"]
params = build / "drive/ablate.txt"
params.write_text("0 0 0 0 0 0 0")
with chess.engine.SimpleEngine.popen_uci(
    [str(build / "chase/drive"), "--uci", "--no-polyglot"],
    env=dict(os.environ, SKAKS_DRIVE_FILE=str(params), SKAKS_UCI_LOG=os.devnull),
) as e:
    e.configure({"Threads": 1, "Hash": 32})
    for label, clear in {
        "control": range(7),
        "tuned": [],
        "without shallow": [0, 1],
        "without quiet": [2],
        "without capture": [3],
        "without null": [4],
        "without first": [6],
        "shallow alone": [2, 3, 4, 6],
    }.items():
        params.write_text(
            " ".join(str(0 if i in clear else v) for i, v in enumerate(tuned))
        )
        for nodes in [60000, 240000]:
            result = e.analyse(b, chess.engine.Limit(nodes=nodes), game=object())
            print(
                label,
                nodes,
                result["depth"],
                result["score"].white(),
                b.variation_san(result["pv"][:5]),
                flush=True,
            )
    e.quit()
