"""Remove openings already used in either eight-thread SPRT before the smoke test."""

from pathlib import Path
import chess.pgn

work = Path("build/profile")


def games(path):
    with path.open() as f:
        for game in iter(lambda: chess.pgn.read_game(f), None):
            assert not game.errors
            yield game


def key(game):
    b = game.board()
    for move in list(game.mainline_moves())[:16]:
        b.push(move)
    return b.epd()


seen = {
    key(game)
    for run in ("root-match", "root-confirm")
    for game in games(work / run / "games.pgn")
}
with (work / "fresh.pgn").open("w") as out:
    for game in games(Path("build/budget/confirm.pgn")):
        if key(game) not in seen:
            print(game, file=out, end="\n\n")
            seen.add(key(game))
