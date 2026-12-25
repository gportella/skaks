"""Group single-decision replays. A change of local bound is not a game loss."""

from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

for path in sys.argv[1:]:
    results = defaultdict(list)
    with Path(path).open() as stream:
        for row in csv.DictReader(stream):
            raised = int(row["score"]) > int(row["alpha"])
            assert int(row["raised"]) == raised
            kind = row["kind"]
            v = (raised, int(row["cost"]), row["fen"])
            results[kind].append(v)
            if kind == "see":
                rank = "before first search" if int(row["rank"]) == 1 else "later"
                results[rank].append(v)
                results[rank + (" equal" if int(row["see"]) == 0 else " other")].append(
                    v
                )
    print(path)
    for k, values in sorted(results.items()):
        print(
            k,
            sum(x for x, _, _ in values),
            "/",
            len(values),
            "positions with reversals",
            len(set(fen for x, _, fen in values if x)),
            "median verification nodes",
            median(c for _, c, _ in values),
        )
