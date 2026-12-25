"""Measure cross-worker overlap in sampled negamax visits, separate from games."""

import json
import os
from contextlib import ExitStack
from pathlib import Path
from experiments.cuts.bench import engine, request, positions
import chess

rows = []
os.environ["SKAKS_ROOT_AUDIT"] = "1"
with ExitStack() as stack:
    p = engine(stack, "../learning/vote", False)
    request(
        p,
        "setoption name Threads value 8\nsetoption name Hash value 128\nisready",
        "readyok",
    )
    for fen in list(positions())[:40]:
        request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
        lines = request(p, "go movetime 250", "bestmove")
        workers = [line.split()[1:] for line in lines if line.startswith("[worker]")]
        assert len(workers) == 8
        choices = [w[2] for w in workers]
        keys = [set(w[4:]) for w in workers]
        union = set.union(*keys)
        move = lines[-1].split()[1]
        assert chess.Move.from_uci(move) in chess.Board(fen).legal_moves
        rows.append(
            dict(
                fen=fen,
                move=move,
                choices=choices,
                depths=[int(w[1]) for w in workers],
                distinct=len(union),
                per_worker=sum(map(len, keys)),
                common=len(keys[0] & set.union(*keys[1:])),
                leader=len(keys[0]),
            )
        )
Path("build/profile/overlap.json").write_text(json.dumps(rows, indent=2))


def total(k):
    return sum(r[k] for r in rows)


print(
    len(rows),
    "positions",
    sum(r["choices"][0] != r["move"] for r in rows),
    "votes changed",
    sum(len(set(r["choices"])) == 1 for r in rows),
    "unanimous",
)
print(total("distinct"), total("per_worker"), total("common"), total("leader"))
