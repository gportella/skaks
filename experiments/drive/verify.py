"""Interleave searches on successive boards. Check exact UCI output except time."""

import json
import os
import statistics
import time
import sys
from contextlib import ExitStack
from pathlib import Path
import chess.engine
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
boards = []
with (build / "sable-comparison/stable-games/games.pgn").open() as f:
    while len(boards) < 300:
        g = chess.pgn.read_game(f)
        boards.extend(n.board() for n in list(g.mainline())[15:55:2])
with ExitStack() as stack:
    engines = []
    before = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else build / "skaks"
    for path in (before, build / "release/src/skaks"):
        eng = stack.enter_context(
            chess.engine.SimpleEngine.popen_uci(
                [str(path), "--uci", "--no-polyglot"],
                env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
            )
        )
        stack.callback(eng.quit)
        eng.configure({"Threads": 1, "Hash": 32})
        engines.append(eng)
    records = []
    for budget in (100, 10000):
        for i, b in enumerate(boards):
            responses = {}
            times = {}
            for j in (i % 2, 1 - i % 2):
                start = time.perf_counter_ns()
                result = engines[j].play(
                    b, chess.engine.Limit(nodes=budget), info=chess.engine.INFO_ALL
                )
                times[j] = (time.perf_counter_ns() - start) / 1000
                assert result.move in b.legal_moves or (
                    not result.move and b.is_game_over()
                )
                responses[j] = [result.move] + [
                    result.info.get(key)
                    for key in (
                        "score",
                        "pv",
                        "nodes",
                        "depth",
                        *(["seldepth"] if len(sys.argv) > 1 else []),
                    )
                ]
            assert responses[0] == responses[1], (i, responses)
            if i >= 10:
                records.append([budget, times[0], times[1]])
        print(
            budget,
            "nodes",
            len(boards),
            "identical",
            *[
                round(statistics.median(r[j] for r in records if r[0] == budget), 2)
                for j in [1, 2]
            ],
            "us",
            flush=True,
        )
    (build / "drive/times.json").write_text(json.dumps(records))
