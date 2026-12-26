"""Count wall time spent on forced turns from a fastchess PGN."""

import os
import re
import sys
from statistics import median

import chess.engine
import chess.pgn

for path in sys.argv[1:]:
    games = 0
    forced = []
    total = 0
    with open(path) as f:
        while game := chess.pgn.read_game(f):
            board = game.board()
            games += 1
            for n in game.mainline():
                if game.headers["White" if board.turn else "Black"] == "Skaks" and (
                    m := re.search(r"/(\d+) ([\d.]+)s, n=(\d+)", n.comment)
                ):
                    total += float(m[2])
                    if board.legal_moves.count() == 1:
                        forced.append((float(m[2]), int(m[1]), int(m[3]), board.fen()))
                board.push(n.move)
    if forced:
        print(
            path,
            games,
            len(forced),
            sum(x[0] for x in forced),
            total,
            [median(col) for col in list(zip(*forced))[:3]],
            max(forced),
        )
    if forced and os.environ.get("SKAKS_BINARY"):
        with chess.engine.SimpleEngine.popen_uci(
            [os.environ["SKAKS_BINARY"], "--uci", "--no-polyglot"],
            env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
        ) as e:
            e.configure({"Threads": 8, "Hash": 128, "Fast Root Search": True})
            samples = []
            for _, _, _, fen in forced:
                b = chess.Board(fen)
                result = e.play(
                    b,
                    chess.engine.Limit(
                        white_clock=1, black_clock=1, white_inc=0.01, black_inc=0.01
                    ),
                    info=chess.engine.INFO_BASIC,
                    game=object(),
                )
                assert result.move in b.legal_moves and result.info["depth"] <= 4
                samples.append((result.info["time"], result.info["nodes"]))
            print(
                "forced replay median time and nodes",
                *[median(col) for col in zip(*samples)],
            )
