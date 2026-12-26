"""Reconcile colors, outcomes and pair scores against the fastchess checkpoint."""

import json
import sys
import re
from collections import Counter, defaultdict
from pathlib import Path
import chess.pgn


def check(path):
    stats = json.loads((path / "match.json").read_text())["stats"]["Skaks vs Base"]
    pairs = defaultdict(dict)
    endings = Counter()
    with (path / "games.pgn").open() as pgn:
        while game := chess.pgn.read_game(pgn):
            assert not game.errors
            tags = game.headers
            assert {tags["White"], tags["Black"]} == {"Skaks", "Base"}
            white = tags["White"] == "Skaks"
            value = {"1-0": 2, "1/2-1/2": 1, "0-1": 0}[tags["Result"]]
            pair = pairs[tuple(game.mainline_moves())[:16]]
            assert white not in pair
            pair[white] = value if white else 2 - value
            endings[tags["Termination"]] += 1
    cap = json.loads((path / "match.json").read_text())["rounds"]
    assert len(pairs) == cap or "was accepted" in (path / "match.log").read_text()
    assert all(len(p) == 2 for p in pairs.values())
    counts = Counter(v for p in pairs.values() for v in p.values())
    if sum(stats[k] for k in ["wins", "losses", "draws"]) < len(pairs) * 2:
        log = (path / "match.log").read_text()
        games = re.findall(
            r"^Finished game (\d+) \((Skaks|Base) vs \w+\): (\S+)", log, re.M
        )
        assert sorted(int(g[0]) for g in games) == list(range(1, 2 * len(pairs) + 1))
        tally = Counter()
        for _, w, res in games:
            value = {"1-0": 2, "1/2-1/2": 1, "0-1": 0}[res]
            tally[value if w == "Skaks" else 2 - value] += 1
        assert counts == tally
        summary = f"Games: {len(games)}, Wins: {counts[2]}, Losses: {counts[0]}, Draws: {counts[1]}"
        assert summary in log
        penta = Counter(sum(p.values()) for p in pairs.values())
        assert "Ptnml(0-2): " + str([penta[i] for i in range(5)]) in log
        print(
            path,
            "verified via full match log",
            counts[2],
            counts[1],
            counts[0],
            endings,
        )
        return
    for i, k in enumerate(["losses", "draws", "wins"]):
        assert counts[i] == stats[k]
    distribution = Counter(
        "LDW"[max(p.values())] + "LDW"[min(p.values())] for p in pairs.values()
    )
    for k in ("LL", "LD", "WL", "DD", "WD", "WW"):
        assert stats["penta_" + k] == distribution["DL" if k == "LD" else k]
    print(path, counts[2], counts[1], counts[0], endings)


for directory in sys.argv[1:]:
    check(Path(directory))
