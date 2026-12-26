"""Cross-check paired openings, score totals, and held-out positions."""

from collections import Counter
import json
from pathlib import Path
import re
import sys
import chess.pgn

work = Path("build/stride")


def exits(path, games=False):
    results = {}
    with path.open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            node = game
            for _ in range(16):
                node = node.next()
                if games:
                    assert node.comment == "book"
            key = node.board().epd()
            if not games:
                assert key not in results
                results[key] = None
                continue
            tags = game.headers
            assert {tags["White"], tags["Black"]} == {"Skaks", "Base"}
            white = tags["White"] == "Skaks"
            pair = results.setdefault(key, {})
            assert white not in pair
            value = {"1-0": 2, "1/2-1/2": 1, "0-1": 0}[tags["Result"]]
            pair[white] = (value if white else 2 - value, tags["Termination"])
    return results


books = {b: set(exits(work / f"{b}.pgn")) for b in ("eight", "screen", "confirm")}
assert len(set.union(*books.values())) == sum(map(len, books.values()))
assert set.union(*books.values()).isdisjoint(
    set(exits(Path("build/drive/game-book.pgn")))
)
for arg in sys.argv[1:]:
    path = Path(arg)
    pairs = exits(path / "games.pgn", True)
    assert set(pairs) <= books[path.name.split("-")[0]]
    assert all(len(p) == 2 for p in pairs.values())
    counts = Counter(x[0] for p in pairs.values() for x in p.values())
    reasons = Counter(x[1] for p in pairs.values() for x in p.values())
    log = (path / "match.log").read_text()
    assert "Finished match" in log
    config = json.loads((path / "match.json").read_text())
    assert len(pairs) == config["rounds"] or "was accepted" in log
    score = (counts[2], counts[1], counts[0])
    summary = f"Games: {len(pairs) * 2}, Wins: {counts[2]}, Losses: {counts[0]}, Draws: {counts[1]}"
    assert summary in log
    penta = Counter(sum(x[0] for x in p.values()) for p in pairs.values())
    assert "Ptnml(0-2): " + str([penta[i] for i in range(5)]) in log
    print(
        path.name,
        score,
        round((counts[2] + counts[1] / 2) * 50 / len(pairs), 2),
        re.findall(r"^LLR: (\S+)", log, re.M)[-1],
        reasons,
    )
