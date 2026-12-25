"""Measure LMR history influence and test alternate divisors at equal nodes."""

import chess.engine
import chess.pgn
import json
import os
from pathlib import Path
import statistics

build = Path(__file__).resolve().parents[2] / "build"
work = build / "drive"
with (work / "holdout.pgn").open() as f:
    openings = [chess.pgn.read_game(f).end().board() for _ in range(20)]
losses = []
for row in map(json.loads, (build / "chase/losses.jsonl").read_text().splitlines()):
    if row["loss"] >= 50:
        b = chess.Board()
        for u in row["moves"]:
            b.push_uci(u)
        losses.append((b, row["best"]))
for divisor in [8000, 1024, 256, 64]:
    env = dict(
        os.environ,
        SKAKS_DRIVE="71 28 71 3 136 0 1",
        SKAKS_UCI_LOG=os.devnull,
        SKAKS_LMR_DIVISOR=str(divisor),
    )
    env.pop("SKAKS_DRIVE_FILE", None)
    log = work / "lmr-counts.txt"
    if divisor == 8000:
        log.write_text("")
        env["SKAKS_LMR_LOG"] = str(log)
    with chess.engine.SimpleEngine.popen_uci(
        [str(build / "chase/history"), "--uci", "--no-polyglot"], env=env
    ) as e:
        e.configure({"Threads": 1, "Hash": 32})

        def analyse(b):
            info = e.analyse(b, chess.engine.Limit(nodes=60000), game=object())
            move = info["pv"][0]
            assert move in b.legal_moves
            return move.uci(), info["depth"]

        choices = [analyse(b) for b in openings]
        if divisor == 8000:
            control = choices
            e.ping()
            counts = [
                list(map(int, row.split())) for row in log.read_text().splitlines()
            ]
            assert len(counts) == len(openings)
            print(
                "opening counts",
                [(max if i == 2 else sum)(xs) for i, xs in enumerate(zip(*counts))],
                flush=True,
            )
        changed = sum(x[0] != y[0] for x, y in zip(control, choices))
        hits = sum(analyse(b)[0] == answer for b, answer in losses)
        print(
            divisor, statistics.mean(i[1] for i in choices), changed, hits, flush=True
        )
        e.quit()
