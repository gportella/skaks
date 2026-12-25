"""Sample one decision per fresh search and verify the exact replay prefix."""

import csv
import os
from collections import defaultdict
from pathlib import Path
import random
from statistics import median
import subprocess as sp
import sys
import tempfile
import chess.pgn
from events import fields

build = Path(__file__).resolve().parents[2] / "build"
work = build / "decisions"
n, samples = map(int, sys.argv[1:3])
skip = int(sys.argv[3])
stratify = "--stratify" in sys.argv
engine = "guard" if stratify else "probe"
dataset = "budget/first-sable-60000" if stratify else "drive/combined-sable"
rng = random.Random(13885 + skip)
stats = defaultdict(list)
with (
    tempfile.TemporaryDirectory() as tmp,
    sp.Popen(
        [work / engine, "--uci", "--no-polyglot"],
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        env=dict(
            os.environ, SKAKS_UCI_LOG=os.devnull, SKAKS_DECISION_PATH=tmp + "/probe"
        ),
        text=True,
    ) as proc,
    (work / f"{'guard-' if stratify else ''}audit-{skip}-{n}-{samples}.csv").open(
        "x"
    ) as out,
    (build / dataset / "games.pgn").open() as games,
):

    def request(cmd, stop):
        print(cmd, file=proc.stdin, flush=True)
        for line in proc.stdout:
            if line.startswith(stop):
                return line.split()[1:]
        raise RuntimeError(cmd)

    def run(fen, index):
        Path(tmp, "probe.target").write_text(str(index))
        request("ucinewgame\nisready", "readyok")
        request(f"position fen {fen}\ngo depth 7", "bestmove")
        return Path(tmp, "probe.events").read_text().splitlines()

    writer = csv.writer(out)
    writer.writerow(["fen", *fields, "score", "cost", "raised"])
    request("uci", "uciok")
    request(
        "setoption name Threads value 1\nsetoption name Hash value 8\nisready",
        "readyok",
    )
    for _ in range(skip):
        chess.pgn.read_headers(games)
    for pos in range(n):
        game = chess.pgn.read_game(games)
        assert not game.errors
        line = list(game.mainline())
        offset = 16 + int(game.headers["White"] != "Skaks")
        ply = rng.choice(range(offset, min(len(line), offset + 60), 2))
        fen = line[ply - 1].board().fen()
        groups = defaultdict(list)
        for item in run(fen, 0):
            if stratify:
                rec = dict(zip(fields, item.split(), strict=True))
                if rec["kind"] == "see":
                    key = "even" if int(rec["see"]) == 0 else "negative"
                elif rec["kind"] == "lmp":
                    key = "quiet-cut" if int(rec["cut"]) else "quiet-other"
                else:
                    continue
                groups[key].append(item)
            else:
                groups[item.split(" ", 2)[1]].append(item)
        for kind, events in groups.items():
            for event in rng.sample(events, min(samples, len(events))):
                row = event.split()
                check = run(fen, int(row[0]))
                assert len(check) == 2 and check[0] == event, (event, check)
                label, score, cost, abort = check[1].split()
                assert label == "result" and abort == "0"
                record = dict(zip(fields, row, strict=True))
                raised = int(int(score) > int(record["alpha"]))
                writer.writerow([fen, *row, score, cost, raised])
                stats[kind].append((raised, int(cost)))
        out.flush()
        if (pos + 1) % 10 == 0 or pos == n - 1:
            print(
                pos + 1,
                {
                    k: (sum(a for a, b in v), len(v), median(b for a, b in v))
                    for k, v in stats.items()
                },
                flush=True,
            )
    print("quit", file=proc.stdin, flush=True)
