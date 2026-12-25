"""Count distinct correction indexes across the opening book, independent of game outcomes."""

from pathlib import Path
import chess.pgn
from functools import reduce
from operator import xor


def salt():
    # Match the piece-square table initialized in board.cpp and zobrist.cpp.
    state = 0xDEADBEEF
    mask = (1 << 64) - 1
    while True:
        state = (state + 0x9E3779B97F4A7C15) & mask
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
        yield z ^ (z >> 31)


stream = salt()
pieces = [[next(stream) for sq in range(64)] for piece in range(12)]
with (Path(__file__).resolve().parents[2] / "build/drive/game-book.pgn").open() as f:
    boards = [game.end().board() for game in iter(lambda: chess.pgn.read_game(f), None)]
for pawns in (True, False):
    old, new = {}, {}
    for board in boards:
        pattern = tuple(
            sorted(
                (p.piece_type - 1 + (0 if p.color else 6), sq)
                for sq, p in board.piece_map().items()
                if (p.piece_type == chess.PAWN) == pawns
            )
        )
        key = reduce(xor, (1 << (sq + int(pawns and p == 6)) for p, sq in pattern), 0)
        old[pattern] = (key ^ (key >> 32)) & 16383
        new[pattern] = reduce(xor, (pieces[p][sq] for p, sq in pattern), 0) & 16383
    print(
        "pawn" if pawns else "nonpawn",
        len(old),
        "patterns",
        len(set(old.values())),
        "old slots",
        len(set(new.values())),
        "new slots",
    )
