"""Cross-check every reversed pair with the book and fastchess's JSON checkpoint."""

from collections import Counter
import json
from pathlib import Path
import sys
import chess.pgn


def read(path):
    with path.open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            node = game
            for _ in range(16):
                node = node.next()
                if path.name == "games.pgn":
                    assert node.comment == "book"
            yield node.board().epd(), game.headers


book = {epd for epd, _ in read(Path("build/stride/screen.pgn"))}
assert len(book) == 64
for arg in sys.argv[1:]:
    path = Path(arg)
    config = json.loads((path / "match.json").read_text())
    stats = config["stats"]["Skaks vs Base"]
    pairs = {}
    reasons = Counter()
    timed = set()
    for epd, tags in read(path / "games.pgn"):
        assert epd in book and {tags["White"], tags["Black"]} == {"Skaks", "Base"}
        white = tags["White"] == "Skaks"
        pair = pairs.setdefault(epd, {})
        assert white not in pair
        score = {"1-0": 2, "1/2-1/2": 1, "0-1": 0}[tags["Result"]]
        pair[white] = score if white else 2 - score
        reasons[tags["Termination"]] += 1
        if tags["Termination"] == "time forfeit":
            timed.add(epd)
    assert all(len(p) == 2 for p in pairs.values())
    assert len(pairs) == 64 or "was accepted" in (path / "match.log").read_text()
    outcomes = Counter(score for p in pairs.values() for score in p.values())
    penta = Counter(sum(p.values()) for p in pairs.values())
    assert [outcomes[i] for i in [2, 1, 0]] == [
        stats[k] for k in ["wins", "draws", "losses"]
    ]
    assert [penta[i] for i in range(5)] == [
        stats["penta_LL"],
        stats["penta_LD"],
        stats["penta_DD"] + stats["penta_WL"],
        stats["penta_WD"],
        stats["penta_WW"],
    ]
    print(
        path.name,
        len(pairs),
        [outcomes[i] for i in [2, 1, 0]],
        round(25 * (2 * outcomes[2] + outcomes[1]) / len(pairs), 2),
        reasons,
    )

    if timed:
        clean = [sum(p.values()) for epd, p in pairs.items() if epd not in timed]
        print(
            "sensitivity only",
            len(clean),
            "pairs without timeouts",
            round(25 * sum(clean) / len(clean), 2),
        )
