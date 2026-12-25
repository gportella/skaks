"""Check whether changing the root scout restores the round 42 defense."""

import chess.engine
import json
import os
from pathlib import Path

build = Path(__file__).resolve().parents[2] / "build"
row = next(
    r
    for r in map(json.loads, (build / "chase/losses.jsonl").read_text().splitlines())
    if r["game"] == "42" and r["ply"] == 54
)
b = chess.Board()
for u in row["moves"]:
    b.push_uci(u)
assert b.fen() == row["fen"]
settings = build / "drive/defense-params.txt"
settings.write_text("0 0 0 0 0 0 0")
with chess.engine.SimpleEngine.popen_uci(
    [str(build / "chase/scout"), "--uci", "--no-polyglot"],
    env=dict(os.environ, SKAKS_DRIVE_FILE=str(settings), SKAKS_UCI_LOG=os.devnull),
) as e:
    e.configure({"Threads": 1, "Hash": 32})
    for mode in range(6):
        settings.write_text(f"71 28 71 3 136 {mode} 1")
        for budget in (60000, 240000):
            info = e.analyse(b, chess.engine.Limit(nodes=budget), game=object())
            print(mode, budget, info["depth"], b.san(info["pv"][0]), flush=True)
    e.quit()
