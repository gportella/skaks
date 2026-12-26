"""One-second eight-thread depth comparison with alternating order."""

from contextlib import ExitStack
from statistics import median
import json
import os
import time
import chess.engine
from .measure import positions, work

rows = []
with ExitStack() as stack:
    engines = {}
    for name in ("reference", "reduced"):
        e = stack.enter_context(
            chess.engine.SimpleEngine.popen_uci(
                [str(work / name), "--uci", "--no-polyglot"],
                env=dict(os.environ, SKAKS_UCI_LOG=os.devnull, SKAKS_SEARCH_STATS="0"),
            )
        )
        e.configure({"Threads": 8, "Hash": 128, "Fast Root Search": True})
        e.analyse(chess.Board(), chess.engine.Limit(depth=9))
        engines[name] = e
    for i, fen in enumerate(positions):
        pair = {}
        for name in list(engines)[:: 1 if i % 2 == 0 else -1]:
            board = chess.Board(fen)
            start = time.monotonic()
            result = engines[name].play(
                board,
                chess.engine.Limit(time=1),
                game=object(),
                info=chess.engine.INFO_ALL,
            )
            assert result.move in board.legal_moves
            pair[name] = dict(
                wall=time.monotonic() - start,
                move=result.move.uci(),
                **{k: result.info[k] for k in ("depth", "seldepth", "nodes", "time")},
            )
        rows.append(pair)
        (work / "parallel.json").write_text(json.dumps(rows, indent=2))
for k in ("depth", "seldepth", "nodes", "time", "wall"):
    print(k, *[median(r[n][k] for r in rows) for n in engines])
delta = [r["reduced"]["depth"] - r["reference"]["depth"] for r in rows]
print(
    "paired median",
    median(delta),
    "deeper",
    sum(d > 0 for d in delta),
    "equal",
    delta.count(0),
    "shallower",
    sum(d < 0 for d in delta),
)
