"""Small SPSA pilot. Optimize puzzle hits, keeping match openings separate."""

import csv
import json
import os
from pathlib import Path
import random
import statistics
import chess.engine

root = Path(__file__).resolve().parents[2]
work = root / "build/drive"
settings = work / "params.txt"
rng = random.Random(927)
with (root / "validation_puzzles/puzzles.csv").open() as f:
    rows = list(csv.DictReader(f))
rng.shuffle(rows)
boards = []
for r in rows:
    b = chess.Board(r["FEN"])
    setup, answer, *_ = r["Moves"].split()
    b.push_uci(setup)
    boards.append((b, answer))

eng = chess.engine.SimpleEngine.popen_uci(
    [str(root / "build/chase/drive"), "--uci", "--no-polyglot"],
    env=dict(os.environ, SKAKS_DRIVE_FILE=str(settings), SKAKS_UCI_LOG=os.devnull),
)
eng.configure({"Threads": 1, "Hash": 4})


def run(params, batch, limit=9000):
    settings.write_text(" ".join(map(str, params)))
    out = []
    for board, answer in batch:
        info = eng.analyse(board, chess.engine.Limit(nodes=limit), game=object())
        choice = info["pv"][0]
        assert choice in board.legal_moves
        out.append((choice.uci() == answer, info["depth"], choice.uci()))
    return out


try:
    center = [80.0, 48.0, 40.0, 5.0, 90.0]
    steps = [28.0, 20.0, 30.0, 2.0, 45.0]
    bounds = [(35, 145), (0, 90), (0, 124), (2, 9), (20, 200)]

    def clamp(v):
        return [max(a, min(x, b)) for x, (a, b) in zip(v, bounds)]

    trace = []
    for i in range(32):
        batch = boards[20 * i : 20 * i + 20]
        direction = [rng.choice([-1, 1]) for _ in center]

        def probe(sign):
            p = clamp([x + sign * d * c for x, d, c in zip(center, direction, steps)])
            return sum(r[0] for r in run([round(x) for x in p] + [0, 1], batch))

        diff = probe(1) - probe(-1)
        gain = 0.35 / (1 + i / 12) ** 0.6
        center = clamp(
            [x + gain * d * c * diff for x, d, c in zip(center, direction, steps)]
        )
        trace.append(center)
        print(i, diff, list(map(round, center)), flush=True)
    tuned = [round(statistics.mean(xs)) for xs in zip(*trace[-10:])] + [0, 1]
    plans = {
        "control": [0] * 7,
        "shallow": [80, 48, 0, 0, 0, 0, 0],
        "first": [0, 0, 0, 0, 0, 0, 1],
        "root": [0, 0, 0, 0, 0, 1, 0],
        "capture": [0, 0, 0, 4, 0, 0, 0],
        "null": [0, 0, 0, 0, 90, 0, 0],
        "tuned": tuned,
        "pvs": tuned[:5] + [1, 1],
    }
    (work / "plans.json").write_text(json.dumps(plans))
    for label, params in plans.items():
        data = run(params, boards[640:], 12000)
        (work / (label + ".json")).write_text(json.dumps(data))
        print(
            label,
            params,
            sum(x[0] for x in data),
            round(statistics.mean(x[1] for x in data), 2),
            flush=True,
        )
finally:
    eng.quit()
