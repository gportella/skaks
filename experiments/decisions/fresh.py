"""Choose new positions without inspecting the scores of the new games."""

import chess.pgn
import random
from pathlib import Path

build = Path(__file__).resolve().parents[2] / "build"
work = build / "decisions"


def games(path):
    with path.open() as stream:
        while g := chess.pgn.read_game(stream):
            assert not g.errors
            yield list(g.mainline())[15].board().board_fen(), g


excluded = set()
for path in ["cutquiet-sable", "cutquiet-12000", "cutquiet-confirm", "cutquiet-clock"]:
    excluded.update(k for k, _ in games(work / path / "games.pgn"))
pool = {k: g for k, g in games(work / "cutquiet-clock.pgn") if k not in excluded}
print(len(pool), "unused")
with (work / "fresh.pgn").open("w") as stream:
    for game in random.Random(49081).sample(list(pool.values()), 50):
        print(game, file=stream, end="\n\n")
