"""Use the stored 100-position reference before spending games on verification."""

import json
from pathlib import Path
from statistics import median
from contextlib import ExitStack
from experiments.tree.measure import positions, launch, search

work = Path("build/nnue_lab")
old = Path("build/ordercost")
prior = json.loads((old / "holdout.json").read_text())
fens = positions + [r["fen"] for r in prior]
base = json.loads((old / "control.json").read_text()) + [r["0"] for r in prior]
with ExitStack() as stack:
    p = launch(stack, "skaks", override=work / "verify")
    rows = [search(p, "fen " + fen, 12) for fen in fens]
(work / "verify.json").write_text(json.dumps(rows, indent=2))
pairs = list(zip(rows, base, strict=True))
assert len(pairs) == 100
print(
    "different",
    sum(a["nodes"] != b["nodes"] for a, b in pairs),
    "moves",
    sum(a["move"] != b["move"] for a, b in pairs),
    "ratio",
    median(a["nodes"] / b["nodes"] for a, b in pairs),
)
