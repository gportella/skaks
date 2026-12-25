"""Review one suspected turning point per lost game with an independent engine."""

from collections import Counter
import json
from pathlib import Path
import sys
import re
import chess.engine
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
results = build / "chase/losses.jsonl"


def sample(game):
    side = game.headers["White"] == "Skaks"
    if game.headers["Result"] != ("0-1" if side else "1-0"):
        return
    candidates = []
    nodes = list(game.mainline())
    # Compare Sable's evaluation before and after each Skaks move.
    for i in range(17, len(nodes) - 1):
        if (i % 2 == 0) != side:
            continue

        def score(n):
            match = re.search(r"([+-]?\d+\.\d+)/", n.comment)
            return float(match[1]) if match else None

        before, after = score(nodes[i - 1]), score(nodes[i + 1])
        if before is None or after is None or before > 1.5:
            continue
        candidates.append((after - before, -i))
    if candidates:
        _, neg = max(candidates)
        node = nodes[-neg]
        return node.parent.board(), node.move


def review(engine, game):
    candidate = sample(game)
    if not candidate:
        return
    board, move = candidate

    def search(position):
        return engine.analyse(position, chess.engine.Limit(nodes=80000), game=object())

    info = search(board)
    best = info["pv"][0]

    def score(info):
        return info["score"].pov(board.turn).score(mate_score=10000)

    def kind(m):
        return (
            "promotion"
            if m.promotion
            else "capture"
            if board.is_capture(m)
            else "check"
            if board.gives_check(m)
            else "quiet"
        )

    def child_score(m):
        child = board.copy()
        child.push(m)
        if child.is_game_over():
            return 10000 if child.is_checkmate() else 0
        return score(search(child))

    loss = 0 if best == move else child_score(best) - child_score(move)
    return dict(
        game=game.headers["Round"],
        fen=board.fen(),
        moves=[m.uci() for m in board.move_stack],
        played=move.uci(),
        best=best.uci(),
        played_kind=kind(move),
        best_kind=kind(best),
        loss=loss,
        ply=board.ply(),
    )


baseline = build / "chase/release-871254/games.pgn"
if not baseline.exists():
    baseline = build / "sable-comparison/stable-games/games.pgn"
with (
    baseline.open() as stream,
    chess.engine.SimpleEngine.popen_uci(sys.argv[1]) as engine,
    results.open("w") as out,
):
    engine.configure({"Threads": 1, "Hash": 32})
    while game := chess.pgn.read_game(stream):
        if row := review(engine, game):
            print(json.dumps(row), file=out, flush=True)
    engine.quit()
rows = list(map(json.loads, results.read_text().splitlines()))
mistakes = [r for r in rows if r["loss"] >= 50]
print(len(rows), "screened", len(mistakes), "lost at least 50 cp")
for key in ["played_kind", "best_kind"]:
    print(key, Counter(r[key] for r in mistakes))
print(
    "early, middle, late by ply",
    Counter(
        "1-40" if r["ply"] < 40 else "41-80" if r["ply"] < 80 else "81+"
        for r in mistakes
    ),
)
