"""Score first moves only. Use development positions unless explicitly requested."""

import argparse
import os
from pathlib import Path
import chess.engine
import json
from collections import Counter

folder = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument("engine", type=Path)
p.add_argument("--split", choices=["dev", "test"], default="dev")
p.add_argument("--nodes", type=int, nargs="+", default=[12000, 60000])
p.add_argument("--uci-launcher", action="store_true")
p.add_argument("--expanded", action="store_true")
p.add_argument("--skip", type=int, default=0)
p.add_argument("--count", type=int)
args = p.parse_args()
if args.expanded:
    folder = folder / "expanded"
data = [
    json.loads(line)
    for line in (folder / f"{args.split}.jsonl").read_text().splitlines()
]
data = data[args.skip :]
if args.count is not None:
    data = data[: args.count]
    assert len(data) == args.count
assert data
cmd = [str(args.engine.resolve())]
if not args.uci_launcher:
    cmd.extend(["--uci", "--no-polyglot"])
with chess.engine.SimpleEngine.popen_uci(
    cmd, env=dict(os.environ, SKAKS_UCI_LOG=os.devnull)
) as e:
    e.configure({"Threads": 1, "Hash": 32})
    for budget in args.nodes:
        total = Counter()
        hits = Counter()
        for row in data:
            b = chess.Board(row["fen"])
            result = e.play(b, chess.engine.Limit(nodes=budget), game=object())
            assert result.move in b.legal_moves
            total[row["kind"]] += 1
            hits[row["kind"]] += result.move.uci() == row["stockfish"]["pv"][0]
        print(
            args.engine.name,
            args.split,
            budget,
            sum(hits.values()),
            "/",
            len(data),
            {k: (hits[k], total[k]) for k in total},
            flush=True,
        )
    e.quit()
