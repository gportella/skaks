"""Check whether the small bonus generalizes to other positions."""

from contextlib import ExitStack
from itertools import islice
from pathlib import Path
from statistics import median
import json
from experiments.cuts.bench import positions
from experiments.tree.measure import positions as prior, launch, search

work = Path("build/ordercost")
seen = {" ".join(f.split()[:4]) for f in prior}
sample = list(
    islice((f for f in positions() if " ".join(f.split()[:4]) not in seen), 100)
)
print(len(sample), flush=True)
assert len(sample) >= 80
with ExitStack() as stack:
    engines = [
        launch(stack, "original"),
        launch(stack, "skaks", override=work / "light"),
    ]
    rows = []
    for i, fen in enumerate(sample):
        pair = {"fen": fen}
        for j in [i % 2, 1 - i % 2]:
            pair[j] = search(engines[j], "fen " + fen, 12)
        rows.append(pair)
(work / "holdout.json").write_text(json.dumps(rows, indent=2))
ratios = [x[1]["nodes"] / x[0]["nodes"] for x in rows]
print(
    median(ratios),
    sum(x < 1 for x in ratios),
    sum(x[0]["move"] != x[1]["move"] for x in rows),
)
for j in [0, 1]:
    print(
        j,
        sum(x[j]["nodes"] for x in rows),
        sum(x[j]["first_cutoffs"] for x in rows)
        / sum(x[j]["move_cutoffs"] for x in rows),
    )
