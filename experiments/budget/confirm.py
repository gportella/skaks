"""Remove screen positions, including transpositions, before confirmation."""

from pathlib import Path
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
work = build / "budget"


def openings(path):
    with path.open() as stream:
        while game := chess.pgn.read_game(stream):
            assert not game.errors
            pos = list(game.mainline())[15].board()
            yield pos.board_fen(), game


excluded = {p for p, _ in openings(work / "save-base-12000/games.pgn")}
assert len(excluded) == 50
with (work / "confirm.pgn").open("w") as out:
    count = 0
    for pos, game in openings(build / "drive/holdout.pgn"):
        if pos not in excluded:
            excluded.add(pos)
            count += 1
            print(game, file=out, end="\n\n")
    print(count, "positions")
    assert count >= 300
