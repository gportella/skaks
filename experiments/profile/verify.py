"""Check single-thread parity and alternate node and time limits on a live pool."""

from contextlib import ExitStack
from pathlib import Path
import json
import re
import chess
from experiments.cuts.bench import engine, request, run

rows = [a for a, _ in json.loads(Path("build/profile/paired.json").read_text())]
assert len(rows) == 100
with ExitStack() as stack:
    p = engine(stack, "../release/src/skaks", False)
    for row in rows:
        result = run(p, row["fen"], "depth 9")
        assert result["move"] == row["move"]
        assert result["depths"][9]["nodes"] == row["depths"]["9"]["nodes"]
    print("100 depth-9 single-thread moves and node totals matched")
    for count in (8, 2, 12, 4):
        request(p, f"setoption name Threads value {count}\nisready", "readyok")
        for row in rows[:8]:
            fen = row["fen"]
            board = chess.Board(fen)
            for limit in ("movetime 120", "nodes 12000"):
                lines = request(p, "position fen " + fen + "\ngo " + limit, "bestmove")
                nodes = [
                    int(m[1])
                    for line in lines
                    if (m := re.search(r"\bnodes (\d+)", line))
                ]
                assert nodes and nodes == sorted(nodes), (count, limit, nodes)
                if limit.startswith("nodes"):
                    assert nodes[-1] <= 12000
                tokens = lines[-1].split()
                board_copy = board.copy()
                board_copy.push_uci(tokens[1])
                if "ponder" in tokens:
                    board_copy.push_uci(tokens[3])
    print("64 searches with alternating limits passed node and legality checks")
