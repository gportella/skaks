"""Measure depth-13 work using the first 16 paired Sable openings."""
import json
import os
from contextlib import ExitStack
from pathlib import Path
from statistics import median

import chess.engine
import chess.pgn

work = Path("build/campaign")
folder = Path.home() / "Library/Application Support/org.encroissant.ponder/engines"
binary = ["build/ponder/skaks-release/src/skaks", "--uci", "--no-polyglot"]
commands = {
    "default": (binary, {"Fast Root Search": False}),
    "fast": (binary, {"Fast Root Search": True}),
    "sable": ([str(folder / "sable/sable-engine")], {}),
    "onyx": ([str(folder / "onyx/onyx")], {"OwnBook": False}),
}
positions = {}
with (work / "sable/games.pgn").open() as f:
    while len(positions) < 16:
        game = chess.pgn.read_game(f)
        assert game and not game.errors
        node = game
        for _ in range(16):
            node = node.next()
            assert node.comment == "book"
        positions[node.board().fen()] = {}
with ExitStack() as stack:
    engines = {}
    for name, (cmd, opts) in commands.items():
        e = stack.enter_context(chess.engine.SimpleEngine.popen_uci(
            cmd, env=dict(os.environ, SKAKS_UCI_LOG=os.devnull), timeout=30
        ))
        e.configure({"Threads": 1, "Hash": 128, **opts})
        engines[name] = e
    for i, (fen, row) in enumerate(positions.items()):
        names = list(engines)
        j = i % len(names)
        for name in names[j:] + names[:j]:
            info = engines[name].analyse(chess.Board(fen), chess.engine.Limit(depth=13),
                                         game=object())
            assert info["depth"] == 13
            row[name] = dict(nodes=info["nodes"], ms=round(info["time"] * 1000),
                             move=info["pv"][0].uci())
        (work / "opening-cost.json").write_text(json.dumps(positions, indent=2))
for name in commands:
    rows = list(positions.values())
    print(name, "median nodes, ms",
          *[median(p[name][k] for p in rows) for k in ("nodes", "ms")],
          "paired ratios to fast",
          *[round(median(p[name][k] / p["fast"][k] for p in rows), 3)
            for k in ("nodes", "ms")])
