"""Bypass one recorded filter and measure the resulting root decision."""

import csv
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
import subprocess as sp
from events import fields

work = Path(__file__).resolve().parents[2] / "build/decisions"
with (
    tempfile.TemporaryDirectory() as tmp,
    sp.Popen(
        [work / "propagate", "--uci", "--no-polyglot"],
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        text=True,
        env=dict(
            os.environ, SKAKS_UCI_LOG=os.devnull, SKAKS_DECISION_PATH=tmp + "/probe"
        ),
    ) as proc,
):

    def request(cmd, stop):
        print(cmd, file=proc.stdin, flush=True)
        info = None
        for line in proc.stdout:
            if line.startswith("info depth "):
                info = line.split()
            if line.startswith(stop):
                return info, line.split()
        raise RuntimeError(cmd)

    def run(fen, index):
        Path(tmp, "probe.target").write_text(str(index))
        request("ucinewgame\nisready", "readyok")
        info, best = request(f"position fen {fen}\ngo depth 7", "bestmove")
        assert int(info[2]) == 7
        return best[1], tuple(info[6:8]), int(info[info.index("nodes") + 1])

    request("uci", "uciok")
    request(
        "setoption name Threads value 1\nsetoption name Hash value 8\nisready",
        "readyok",
    )
    for path in sys.argv[1:]:
        baseline = {}
        counts = Counter()
        with open(path) as stream, open(path + ".root", "w") as dest:
            out = csv.writer(dest)
            out.writerow(
                [
                    "fen",
                    "index",
                    "kind",
                    "base",
                    "trial",
                    "old_score",
                    "score",
                    "nodes_delta",
                ]
            )
            for row in csv.DictReader(stream):
                if int(row["raised"]) == 0:
                    continue
                fen = row["fen"]
                if fen not in baseline:
                    baseline[fen] = run(fen, 0)
                old, prior, n = baseline[fen]
                new, score, m = run(fen, row["index"])
                assert Path(tmp, "probe.events").read_text().split() == [
                    row[f] for f in fields
                ]
                key = (
                    "quiet"
                    if row["kind"] == "lmp"
                    else "equal"
                    if row["see"] == "0"
                    else "negative"
                )
                counts[key, "checked"] += 1
                counts[key, "move"] += old != new
                counts[key, "score"] += prior != score
                out.writerow([fen, row["index"], key, old, new, prior, score, m - n])
        print(path, counts, flush=True)
    print("quit", file=proc.stdin, flush=True)
