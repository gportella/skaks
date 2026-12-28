"""Screen lost games with an independent engine before blaming a score drop."""

import json
import os
from pathlib import Path
import re
import sys
import chess.engine
import chess.pgn


def points(game):
    white = game.headers["White"] == "Nova"
    if game.headers["Result"] != ("0-1" if white else "1-0"):
        return []
    plies = list(game.mainline())
    candidates = []
    for i in range(16 + int(not white), len(plies) - 2, 2):
        a, b, c = [
            re.match(r"([+-]?[0-9.]+)/(\d+).*?n=(\d+)", n.comment)
            for n in plies[i : i + 3]
        ]
        if not (a and b and c) or int(a[3]) < 1000 or abs(float(a[1])) > 1.5:
            continue
        # Both published scores are relative to the engine that played.
        surprise = float(a[1]) + float(b[1])
        swing = float(a[1]) - float(c[1])
        candidates.append((max(surprise, swing), i, int(a[2]), int(a[3])))
    rows = []
    for gap, i, depth, nodes in sorted(candidates, reverse=True)[:3]:
        n = plies[i]
        rows.append(
            dict(
                round=game.headers["Round"],
                ply=i + 1,
                fen=n.parent.board().fen(),
                played=n.move.uci(),
                depth=depth,
                nodes=nodes,
                swing=round(gap, 2),
            )
        )
    return rows


def review(engine, row, budget):
    board = chess.Board(row["fen"])
    move = board.parse_uci(row["played"])
    limit = chess.engine.Limit(nodes=budget)

    def score(info):
        return info["score"].pov(board.turn).score(mate_score=10000)

    best = engine.analyse(board, limit, game=object())
    choice = best["pv"][0]
    played = (
        best
        if choice == move
        else engine.analyse(board, limit, game=object(), root_moves=[move])
    )
    row.update(
        best=choice.uci(),
        best_cp=score(best),
        played_cp=score(played),
        loss=max(0, score(best) - score(played)),
        budget=budget,
    )


def main():
    binary, out, *files = sys.argv[1:]
    out = Path(out)
    data = []
    with chess.engine.SimpleEngine.popen_uci(
        binary, env={**os.environ, "SKAKS_UCI_LOG": os.devnull}
    ) as engine:
        engine.configure({"Threads": 1, "Hash": 128})
        for f in files:
            with Path(f).open() as stream:
                while game := chess.pgn.read_game(stream):
                    assert not game.errors
                    for row in points(game):
                        row["file"] = f
                        review(engine, row, 120000)
                        if row["loss"] >= 45:
                            review(engine, row, 600000)
                        data.append(row)
                        out.write_text(json.dumps(data, indent=2))
    print(
        len(data),
        "positions",
        sum(r["loss"] >= 45 for r in data),
        "confirmed at 600k nodes",
    )


if __name__ == "__main__":
    main()
