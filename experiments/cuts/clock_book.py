"""Reserve 100 paired openings outside both previous tests."""

from pathlib import Path
import random
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"


def book(path, played=False):
    lines = {}
    with path.open() as f:
        for game in iter(lambda: chess.pgn.read_game(f), None):
            moves = list(game.mainline())
            assert not game.errors and (played or len(moves) == 16)
            lines[moves[15].board().epd()] = game
    return lines


games = book(build / "drive/game-book.pgn")
used = set(book(build / "budget/confirm.pgn"))
for path in build.glob("cuts/*-screen/games.pgn"):
    seen = set(book(path, True))
    assert len(seen) == 60
    used.update(seen)
pool = [game for fen, game in games.items() if fen not in used]
print(len(pool), "available")
with (build / "cuts/clock.pgn").open("w") as out:
    for game in random.Random(732115).sample(pool, 100):
        print(game, file=out, end="\n\n")
