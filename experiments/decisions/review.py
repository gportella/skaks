"""Independently compare changed root moves at two fixed node budgets."""

from pathlib import Path
import chess.engine
import chess
import csv
import shutil
import sys
from collections import defaultdict

exe = shutil.which("stockfish")
work = Path(__file__).resolve().parents[2] / "build/decisions"
with (
    chess.engine.SimpleEngine.popen_uci(exe, timeout=120) as e,
    (work / "review.csv").open("w") as stream,
):
    e.configure({"Threads": 1, "Hash": 32})
    print(e.id, flush=True)
    writer = csv.writer(stream)
    writer.writerow(
        ["fen", "kind", "base", "trial", "budget", "base_cp", "trial_cp", "delta"]
    )
    for nodes in [100000, 400000]:
        cache = {}
        groups = defaultdict(list)
        for path in sys.argv[1:]:
            with open(path) as f:
                for r in csv.DictReader(f):
                    if r["base"] == r["trial"]:
                        continue
                    b = chess.Board(r["fen"])
                    scores = []
                    for move in [r["base"], r["trial"]]:
                        key = (r["fen"], move)
                        if key not in cache:
                            m = b.parse_uci(move)
                            result = e.analyse(
                                b,
                                chess.engine.Limit(nodes=nodes),
                                root_moves=[m],
                                game=object(),
                            )
                            assert result["pv"][0] == m
                            cache[key] = (
                                result["score"].pov(b.turn).score(mate_score=100000)
                            )
                        scores.append(cache[key])
                    delta = scores[1] - scores[0]
                    groups[r["kind"]].append(delta)
                    writer.writerow(
                        [
                            r["fen"],
                            r["kind"],
                            r["base"],
                            r["trial"],
                            nodes,
                            *scores,
                            delta,
                        ]
                    )
        print(nodes, dict(groups), flush=True)
        stream.flush()
    e.quit()
