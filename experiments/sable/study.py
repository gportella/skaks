"""Export playable positions with separate reference and game lines."""

from pathlib import Path
import json
import sys
import chess.engine
import chess.pgn

work = Path(__file__).resolve().parents[2] / "build/chase"
rows = [
    r
    for r in map(json.loads, (work / "losses.jsonl").read_text().splitlines())
    if r["loss"] >= 50
]
path = work / "Sable-study.pgn"
with chess.engine.SimpleEngine.popen_uci(sys.argv[1]) as engine, path.open("w") as out:
    engine.configure({"Threads": 1, "Hash": 32})
    for i, r in enumerate(sorted(rows, key=lambda x: -x["loss"]), 1):
        board = chess.Board()
        for uci in r["moves"]:
            board.push_uci(uci)
        assert board.fen() == r["fen"]
        g = chess.pgn.Game()
        g.setup(board)
        g.headers["Event"] = (
            f"Skaks vs Sable | Position {i:02} | Match round {r['game']}"
        )
        g.headers["Round"] = str(i)
        g.headers["Site"] = "Local"
        g.headers["Date"] = "2026.12.25"
        g.headers["White"], g.headers["Black"] = (
            ("Skaks", "Sable 3.0.0") if board.turn else ("Sable 3.0.0", "Skaks")
        )
        g.comment = f"{'White' if board.turn else 'Black'} to move. Find an improvement for Skaks. Both lines use {engine.id['name']} at 80,000 nodes after the first move."
        for key in ["best", "played"]:
            child = board.copy()
            move = child.parse_uci(r[key])
            child.push(move)
            node = g.add_variation(move)
            label = "Reference move" if key == "best" else "Skaks played this move"
            if child.is_game_over():
                node.comment = label + ". " + child.result()
                continue
            info = engine.analyse(child, chess.engine.Limit(nodes=80000), game=object())
            node.comment = (
                f"{label}. Evaluation for Skaks {info['score'].pov(board.turn)}."
            )
            for reply in info["pv"][:7]:
                node = node.add_variation(reply)
        print(g, file=out, end="\n\n")
    engine.quit()
with path.open() as stream:
    count = 0
    while g := chess.pgn.read_game(stream):
        assert not g.errors and len(g.variations) == 2
        count += 1
    assert count == len(rows)
    print("Verified", count, "PGN positions")
