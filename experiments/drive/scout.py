"""Compare root scouts on held-out tactics and known mistakes."""

import chess.engine
import csv
import json
import os
from pathlib import Path
import random
import statistics

root = Path(__file__).resolve().parents[2]
work = root / "build/drive"
with (root / "validation_puzzles/puzzles.csv").open() as f:
    rows = list(csv.DictReader(f))
random.Random(927).shuffle(rows)
tactics = []
for row in rows[640:]:
    b = chess.Board(row["FEN"])
    setup, answer, *_ = row["Moves"].split()
    b.push_uci(setup)
    tactics.append((b, answer))
losses = []
for row in map(
    json.loads, (root / "build/chase/losses.jsonl").read_text().splitlines()
):
    if row["loss"] < 50:
        continue
    b = chess.Board()
    for move in row["moves"]:
        b.push_uci(move)
    losses.append((b, row["best"]))
settings = work / "scout-params.txt"
settings.write_text("0 0 0 0 0 0 0")
with chess.engine.SimpleEngine.popen_uci(
    [str(root / "build/chase/scout"), "--uci", "--no-polyglot"],
    env=dict(os.environ, SKAKS_DRIVE_FILE=str(settings), SKAKS_UCI_LOG=os.devnull),
) as e:
    e.configure({"Threads": 1, "Hash": 4})
    for mode in (0, 1, 2, 3, 4, 5):
        settings.write_text(f"71 28 71 3 136 {mode} 1")
        for label, batch, budget in [
            ("tactics", tactics, 12000),
            ("losses", losses, 60000),
        ]:
            out = []
            for b, answer in batch:
                i = e.analyse(b, chess.engine.Limit(nodes=budget), game=object())
                choice = i["pv"][0]
                assert choice in b.legal_moves
                out.append([choice.uci() == answer, i["depth"], choice.uci()])
            print(
                mode,
                label,
                len(batch),
                sum(x[0] for x in out),
                round(statistics.mean(x[1] for x in out), 2),
                flush=True,
            )
            (work / f"scout-{mode}-{label}.json").write_text(json.dumps(out))
    e.quit()
