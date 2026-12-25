"""Reconcile each SPRT with the PGN and save a compact record of paired games."""

import csv
import hashlib
from pathlib import Path
import re
import chess.pgn
from experiments.signals.report import check

release = Path("build/ponder/releases/0.23.0")
digest = hashlib.sha256((release / "skaks").read_bytes()).hexdigest()
openings = {}
records = []
for opponent in ("old", "recent", "sable", "sable-single"):
    folder = release / opponent
    assert (folder / "inputs.sha256").read_text().split()[0] == digest
    log = (folder / "match.log").read_text()
    assert "Finished match" in log
    check(folder, seen=set())
    games = int(re.findall(r"Games: (\d+)", log)[-1])
    pairs = {}
    with (folder / "games.pgn").open() as stream:
        for game in iter(lambda: chess.pgn.read_game(stream), None):
            assert not game.errors
            tags = game.headers
            key = int(tags["Round"])
            moves = list(game.mainline_moves())
            assert len(moves) == int(tags["PlyCount"])
            opening = " ".join(move.uci() for move in moves[:16])
            assert openings.setdefault(key, opening) == opening
            white = tags["White"] == "Skaks"
            points = {"1-0": 1, "1/2-1/2": 0.5, "0-1": 0}[tags["Result"]]
            pairs.setdefault(key, {})[white] = (
                points if white else 1 - points,
                tags["Termination"],
            )
    complete = {key: pair for key, pair in pairs.items() if len(pair) == 2}
    assert len(complete) * 2 == games
    for key, pair in sorted(complete.items()):
        records.append([opponent, key, openings[key], *pair[True], *pair[False]])
with (release / "pairs.csv").open("w", newline="") as out:
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "opponent",
            "round",
            "opening_uci",
            "white_points",
            "white_end",
            "black_points",
            "black_end",
        ]
    )
    writer.writerows(records)
print("Candidate SHA-256", digest)
