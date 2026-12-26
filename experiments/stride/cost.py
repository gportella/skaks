"""Measure search work and verify the matched references against the previous pass."""

from contextlib import ExitStack
from pathlib import Path
from statistics import median
import json
import sys
from experiments.tree.measure import launch, positions, search

work = Path("build/stride")
rows = json.loads(Path("build/tree/shape.json").read_text())
assert len(rows) == len(positions)
data = {}
for name in ["base", "reduced", *sys.argv[1:]]:
    with ExitStack() as stack:
        p = launch(stack, "skaks", override=work / name)
        searches = [search(p, "fen " + fen, 12) for fen in positions]
    if name in ("base", "reduced"):
        key = "base" if name == "base" else "reduce"
        for x, y in zip(searches, rows):
            assert all(x[k] == y[key][k] for k in ("nodes", "move"))
    data[name] = searches
    (work / "cost.json").write_text(json.dumps(data, indent=2))
    if name == "base":
        continue
    for other in ("base", "reduced"):
        ratios = [x["nodes"] / y["nodes"] for x, y in zip(searches, data[other])]
        print(
            name,
            "vs",
            other,
            "median ratio",
            round(median(ratios), 3),
            "smaller",
            sum(x < 1 for x in ratios),
            "changed",
            sum(x["move"] != y["move"] for x, y in zip(searches, data[other])),
            flush=True,
        )
