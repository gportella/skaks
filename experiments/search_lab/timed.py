"""Interleave playable variants at equal time, and verify the lab control."""

import json
import os
from contextlib import ExitStack
from statistics import median

import chess.engine
from run import work

folder = work / "test"
positions = json.loads((work / "positions.json").read_text())[288:]


def read(name):
    rows = list(map(json.loads, (folder / f"{name}.jsonl").read_text().splitlines()))
    assert len(rows) == len(positions) == 80
    return rows


def start(stack, mode):
    path = work.parent if mode == "release" else work
    cmd = [str(path / "skaks"), "--uci", "--no-polyglot"]
    env = dict(os.environ, LAB=mode, SKAKS_UCI_LOG=os.devnull)
    engine = stack.enter_context(
        chess.engine.SimpleEngine.popen_uci(cmd, env=env, cwd=folder)
    )
    stack.callback(engine.quit)
    engine.configure({"Threads": 1, "Hash": 16})
    return engine


boards = []
for moves in positions:
    board = chess.Board()
    for move in moves:
        board.push_uci(move)
    boards.append(board)

with ExitStack() as stack:
    engine = start(stack, "release")
    for board, row in zip(boards, read("base"), strict=True):
        info = engine.analyse(board, chess.engine.Limit(depth=7), game=object())
        assert [info["pv"][0].uci(), info["depth"], info["nodes"]] == row[:3]
    print(
        "Release agrees with lab control on all moves, depths and node counts.",
        flush=True,
    )

modes = ["base", "policy", "risk", "unstable"]
teacher = read("collect")
with ExitStack() as stack:
    engines = {m: start(stack, m) for m in modes}
    files = {
        m: stack.enter_context((folder / f"time_{m}.jsonl").open("w")) for m in modes
    }
    for i, board in enumerate(boards):
        k = i % len(modes)
        for mode in modes[k:] + modes[:k]:
            info = engines[mode].analyse(
                board, chess.engine.Limit(time=0.05), game=object()
            )
            move = info["pv"][0]
            assert move in board.legal_moves
            row = [move.uci(), info["depth"], info["nodes"], info["time"]]
            print(json.dumps(row), file=files[mode], flush=True)

for m in modes:
    rows = read("time_" + m)
    hits = sum(r[0] == t[0] for r, t in zip(rows, teacher, strict=True))
    print(
        m,
        "agreement",
        hits,
        "median depth",
        median(r[1] for r in rows),
        "median seconds",
        median(r[3] for r in rows),
    )
