"""Replay the exact one-thread search from the escape-ordering trial."""

from contextlib import ExitStack
from pathlib import Path
import json
import sys
from experiments.tree.measure import positions, launch, search

fens = positions + [
    r["fen"] for r in json.loads(Path("build/ordercost/holdout.json").read_text())
]
expected = json.loads(Path("build/replies/light.json").read_text())
assert len(fens) == len(expected) == 100
with ExitStack() as stack:
    p = launch(stack, "skaks", override=Path(sys.argv[1]).resolve())
    for i, (fen, ref) in enumerate(zip(fens, expected, strict=True)):
        result = search(p, "fen " + fen, 12)
        for k in ("move", "nodes"):
            assert result[k] == ref[k], (i, fen, k, result[k], ref[k])
print("Matched all 100 moves and node totals")
