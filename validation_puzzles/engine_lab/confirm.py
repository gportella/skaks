"""Recheck preliminary answers at a larger Stockfish budget."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import json
import chess.engine
from mine import assess

src = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("build/puzzle-lab")


def verify(part):
    with (
        chess.engine.SimpleEngine.popen_uci(
            str(Path(sys.argv[1]).resolve()), timeout=60
        ) as e,
        (src / f"verified{part}.jsonl").open("w") as out,
    ):
        e.configure({"Threads": 1, "Hash": 32})
        for row in map(
            json.loads, (src / f"part{part}.jsonl").read_text().splitlines()
        ):
            deep = assess(e, chess.Board(row["fen"]), 400000)
            if deep and deep["pv"][0] == row["stockfish"]["pv"][0]:
                row["confirmation"] = deep
                print(json.dumps(row), file=out, flush=True)
        e.quit()


with ThreadPoolExecutor(3) as pool:
    list(pool.map(verify, range(3)))
