"""Check whether hash capacity changes the matched cold searches."""

from contextlib import ExitStack
from statistics import median
import json
from experiments.tree.measure import work, launch, request, search

cold = [r for r in json.loads((work / "cold.json").read_text()) if r["depth"] == 12]
assert len(cold) == 20
with ExitStack() as stack:
    p = launch(stack, "skaks")
    for size in (32, 512):
        request(p, f"setoption name Hash value {size}\nisready", "readyok")
        rows = [search(p, "fen " + r["fen"], 12) for r in cold]
        (work / f"hash-{size}.json").write_text(json.dumps(rows, indent=2))
        print(
            size,
            median(x["nodes"] / r["skaks"]["nodes"] for x, r in zip(rows, cold)),
            "identical nodes",
            sum(x["nodes"] == r["skaks"]["nodes"] for x, r in zip(rows, cold)),
            "leaf cutoff",
            sum(x["tt_cutoffs"] - x["main_cuts"] for x in rows)
            / sum(x["tt_probes"] - x["main_probes"] for x in rows),
        )
