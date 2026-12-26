"""Replay the preceding searches of Skaks as Black in round 42."""

import os
import re
import sys

import chess.engine
import chess.pgn

with open(sys.argv[1]) as f:
    while game := chess.pgn.read_game(f):
        if game.headers["Round"] == "42" and game.headers["Black"] == "Skaks":
            break
assert game
turns = list(game.mainline())[17:44:2]
assert turns[-1].move.uci() == "d6d5"
for mode in ["fen", "line", "warm", "clear hash", "reset"]:
    with chess.engine.SimpleEngine.popen_uci(
        ["build/ponder/releases/fast-root/skaks", "--uci", "--no-polyglot"],
        env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
    ) as e:
        e.configure({"Fast Root Search": True, "Hash": 128, "Threads": 1})
        for n in turns[-1:] if mode in ("fen", "line") else turns:
            b = n.parent.board()
            if mode == "fen":
                b.clear_stack()
            nodes = int(re.search(r"n=(\d+)", n.comment)[1])
            if n == turns[-1] and mode == "clear hash":
                e.configure({"Hash": 64})
                e.configure({"Hash": 128})
            info = e.analyse(
                b,
                chess.engine.Limit(nodes=nodes),
                game=object() if mode == "reset" and n == turns[-1] else game,
            )
        print(
            mode,
            info["depth"],
            info["nodes"],
            info["score"].relative,
            b.variation_san(info["pv"][:5]),
            flush=True,
        )
