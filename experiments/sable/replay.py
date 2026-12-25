"""Measure recovery of the verified missed moves from the original match."""

from pathlib import Path
import json
import os
import sys
import chess.engine

build = Path(__file__).resolve().parents[2] / "build"
work = build / "chase"
rows = [
    r
    for r in map(json.loads, (work / "losses.jsonl").read_text().splitlines())
    if r["loss"] >= 50
]
for name in sys.argv[1:] or [
    "release",
    "threat",
    "retry",
    "both",
    "shallow",
    "context",
    "stack",
]:
    binary = build / "skaks" if name == "release" else work / name
    env = dict(os.environ, SKAKS_UCI_LOG=os.devnull)
    if name in ("tuned", "guard"):
        binary = work / "drive" if name == "tuned" else work / "guard"
        env.pop("SKAKS_DRIVE_FILE", None)
        plan = json.loads((build / "drive/plans.json").read_text())["tuned"]
        env["SKAKS_DRIVE"] = " ".join(map(str, plan))
    with chess.engine.SimpleEngine.popen_uci(
        [str(binary), "--uci", "--no-polyglot"],
        env=env,
    ) as engine:
        engine.configure({"Threads": 1, "Hash": 32})
        for budget in (
            [60000, 240000] if name in ("release", "tuned", "guard") else [60000]
        ):
            results = []
            for row in rows:
                board = chess.Board()
                for move in row["moves"]:
                    board.push_uci(move)
                assert board.fen() == row["fen"]
                info = engine.analyse(
                    board, chess.engine.Limit(nodes=budget), game=object()
                )
                results.append(
                    dict(
                        game=row["game"],
                        choice=info["pv"][0].uci(),
                        depth=info["depth"],
                    )
                )
            print(
                name,
                budget,
                "positions",
                len(rows),
                "best",
                sum(r["best"] == s["choice"] for r, s in zip(rows, results)),
                "repeat",
                sum(r["played"] == s["choice"] for r, s in zip(rows, results)),
                "mean depth",
                round(sum(r["depth"] for r in results) / len(results), 2),
                flush=True,
            )
            (work / f"{name}-{budget}.json").write_text(json.dumps(results))
        engine.quit()
