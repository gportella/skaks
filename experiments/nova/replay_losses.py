"""Find score drops in Nova losses and replay with fixed work and cold tables."""

from contextlib import ExitStack
from pathlib import Path
import json
import os
import re
import sys

import chess.engine
import chess.pgn


def losses(path):
    with path.open() as f:
        while game := chess.pgn.read_game(f):
            assert not game.errors
            white = game.headers["White"] == "Nova"
            if game.headers["Result"] != ("0-1" if white else "1-0"):
                continue
            moves = list(game.mainline())[16 + int(not white) :: 2]
            swings = []
            for n, nxt in zip(moves, moves[1:]):
                a = re.match(r"([+-]?[0-9.]+)/(\d+).*?n=(\d+)", n.comment)
                b = re.match(r"([+-]?[0-9.]+)/", nxt.comment)
                if not a or not b or abs(float(a[1])) > 1.5 or int(a[3]) < 1000:
                    continue
                swings.append((float(a[1]) - float(b[1]), n, int(a[2]), int(a[3])))
            if not swings:
                continue
            drop, node, depth, nodes = max(swings, key=lambda x: x[0])
            if drop <= 0:
                continue
            yield dict(
                path=str(path),
                round=game.headers["Round"],
                white=white,
                drop=round(drop, 2),
                move=node.move.uci(),
                depth=depth,
                nodes=nodes,
                fen=node.parent.board().fen(),
                ply=node.ply(),
            )


def launch(stack, exe):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SKAKS_")}
    env["SKAKS_UCI_LOG"] = os.devnull
    engine = stack.enter_context(
        chess.engine.SimpleEngine.popen_uci(
            [str(Path(exe).resolve()), "--uci", "--no-polyglot"], env=env
        )
    )
    engine.configure(
        {"Threads": 1, "Hash": 128, "Fast Root Search": True, "SyzygyPath": ""}
    )
    return engine


def main():
    out, ref, trial, *games = sys.argv[1:]
    rows = [r for g in games for r in losses(Path(g))]
    with ExitStack() as stack:
        engines = [launch(stack, p) for p in (ref, trial)]
        for row in rows:
            board = chess.Board(row["fen"])
            for key, engine in zip(("ref", "trial"), engines):
                picks = []
                for budget in (row["nodes"] // 2, row["nodes"], row["nodes"] * 2):
                    a = engine.play(
                        board, chess.engine.Limit(nodes=budget), game=object()
                    )
                    assert a.move in board.legal_moves
                    picks.append(a.move.uci())
                row[key] = picks
            if row["ref"] != row["trial"]:
                a = engines[0].play(
                    board,
                    chess.engine.Limit(nodes=max(300000, row["nodes"] * 5)),
                    game=object(),
                )
                row["deeper"] = a.move.uci()
    Path(out).write_text(json.dumps(rows, indent=2))
    print(
        "losses with a swing",
        len(rows),
        "changed",
        sum(r["ref"] != r["trial"] for r in rows),
    )
    for k in ("ref", "trial"):
        print(
            k,
            "deeper agreement",
            sum(r[k].count(r["deeper"]) for r in rows if "deeper" in r),
        )


if __name__ == "__main__":
    main()
