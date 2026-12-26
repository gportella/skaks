"""Compare the first searched turn for both colors of each opening pair."""
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

import chess.pgn


def compare(path):
    groups = defaultdict(dict)
    with path.open() as pgn:
        while game := chess.pgn.read_game(pgn):
            assert not game.errors
            turn = game
            while turn.variations and turn.next().comment == "book":
                turn = turn.next()
            if not turn.variations:
                continue
            board = turn.board()
            name = game.headers["White" if board.turn else "Black"]
            first = turn.next()
            match = re.search(r"/(\d+) ([\d.]+)s, n=(\d+), sd=(\d+)", first.comment)
            if not match:
                continue
            d, t, n, sd = match.groups()
            pair = groups[(game.headers["Round"], board.fen())]
            assert name not in pair
            pair[name] = (int(d), int(sd), round(float(t) * 1000), int(n), first.move)

    pairs = [p for p in groups.values() if len(p) == 2]
    opponent, = set(pairs[0]) - {"Skaks"}
    print(path, len(pairs), "pairs, same move",
          sum(p["Skaks"][-1] == p[opponent][-1] for p in pairs))
    for player in ("Skaks", opponent):
        print(player, "depth, seldepth, ms, nodes",
              [median(p[player][k] for p in pairs) for k in range(4)])
    print("median paired depth difference",
          median(p["Skaks"][0] - p[opponent][0] for p in pairs))


for arg in sys.argv[1:]:
    compare(Path(arg))
