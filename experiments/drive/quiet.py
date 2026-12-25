"""Screen one change at a time against the tuned search, then interactions."""

import chess.engine
import json
import os
from pathlib import Path
import statistics
import sys

root = Path(__file__).resolve().parents[2]
work = root / "build/drive"
positions = list(
    map(
        json.loads,
        (root / "validation_puzzles/engine_lab/dev.jsonl").read_text().splitlines(),
    )
)
for mode in list(map(int, sys.argv[1:])) or [0, 1, 2, 4, 8, 6, 9, 15]:
    env = dict(
        os.environ,
        SKAKS_DRIVE="71 28 71 3 136 0 1",
        SKAKS_QUIET_MODE=str(mode),
        SKAKS_UCI_LOG=os.devnull,
    )
    env.pop("SKAKS_DRIVE_FILE", None)
    with chess.engine.SimpleEngine.popen_uci(
        [str(root / "build/chase/quiet"), "--uci", "--no-polyglot"], env=env
    ) as e:
        e.configure({"Threads": 1, "Hash": 32})
        for budget in (12000, 60000):
            results = []
            for row in positions:
                b = chess.Board(row["fen"])
                info = e.analyse(b, chess.engine.Limit(nodes=budget), game=object())
                move = info["pv"][0]
                assert move in b.legal_moves
                results.append(
                    dict(
                        id=row["id"],
                        choice=move.uci(),
                        depth=info["depth"],
                        correct=move.uci() == row["stockfish"]["pv"][0],
                        kind=row["kind"],
                    )
                )
            print(
                mode,
                budget,
                len(results),
                sum(r["correct"] for r in results),
                sum(r["correct"] and r["kind"] == "quiet" for r in results),
                round(statistics.mean(r["depth"] for r in results), 2),
                flush=True,
            )
            (work / f"quiet-{mode}-{budget}.json").write_text(json.dumps(results))
        e.quit()
