"""Disjoint opening exits for eight-thread, screening and confirmation games."""

from pathlib import Path
import chess.pgn
import random


def openings(name):
    with Path(name).open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            line = list(game.mainline_moves())
            if len(line) < 16:
                continue
            b = chess.Board()
            for m in line[:16]:
                b.push(m)
            yield b.epd(), game


seen = {key for key, _ in openings("build/drive/game-book.pgn")}
pool = []
for path in (
    "build/profile/fresh.pgn",
    "build/budget/confirm.pgn",
    "build/drive/holdout.pgn",
):
    for key, game in openings(path):
        if key not in seen:
            pool.append(game)
            seen.add(key)
random.Random(348127).shuffle(pool)
print(len(pool))
assert len(pool) >= 96 + 64 + 192
for name, games in (
    ("eight", pool[:96]),
    ("screen", pool[96:160]),
    ("confirm", pool[160:]),
):
    with Path(f"build/stride/{name}.pgn").open("x") as f:
        for game in games:
            print(game, file=f, end="\n\n")
