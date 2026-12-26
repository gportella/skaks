"""Re-use verified depth-12 control runs on the same 100 game positions."""

from contextlib import ExitStack
from pathlib import Path
import json
from statistics import median
import sys

from experiments.tree.measure import positions, launch, search

work = Path("build/replies")
old = Path("build/ordercost")
prior = json.loads((old / "holdout.json").read_text())
fens = positions + [r["fen"] for r in prior]
base = json.loads((old / "control.json").read_text()) + [r["0"] for r in prior]
assert len(fens) == len(base) == 100
assert len({" ".join(f.split()[:4]) for f in fens}) == 100
for name in sys.argv[1:]:
    with ExitStack() as stack:
        path = work / name if name != "light" else old / name
        p = launch(stack, "skaks", override=path)
        rows = [search(p, "fen " + fen, 12) for fen in fens]
    (work / f"{name}.json").write_text(json.dumps(rows, indent=2))
    paired = list(zip(rows, base, strict=True))
    print(
        name,
        "median ratio",
        median(a["nodes"] / b["nodes"] for a, b in paired),
        "fewer",
        sum(a["nodes"] < b["nodes"] for a, b in paired),
        "move changes",
        sum(a["move"] != b["move"] for a, b in paired),
        "first cutoff",
        sum(a["first_cutoffs"] for a in rows) / sum(a["move_cutoffs"] for a in rows),
        flush=True,
    )
