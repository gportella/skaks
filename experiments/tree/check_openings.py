"""Verify actual played positions, including transposed lines, after a holdout run."""
from collections import Counter

import chess.pgn
from .measure import work


def exits(name):
    counts = Counter()
    with (work / name / "games.pgn").open() as stream:
        while game := chess.pgn.read_game(stream):
            assert not game.errors
            node = game
            for _ in range(16):
                node = node.next()
                assert node.comment == "book"
            counts[node.board().epd()] += 1
    assert counts and set(counts.values()) == {2}
    return set(counts)


screen = exits("extended-REDUCE")
confirmation = exits("confirmation")
assert screen.isdisjoint(confirmation)
print(len(screen), "screen pairs,", len(confirmation), "confirmation pairs, no shared positions")
