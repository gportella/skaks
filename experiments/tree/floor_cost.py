"""Fixed depth, one worker and identical start positions for quiet LMR tests."""

import json
import os
from contextlib import ExitStack
from statistics import median
from .measure import launch, work, positions, search

rows = json.loads((work / "shape.json").read_text())
assert len(rows) == len(positions)
data = [{} for _ in rows]
for name in ("BASE", "HORIZON", "SHALLOW"):
    with ExitStack() as stack:
        for key in ["TREE_HORIZON", "TREE_SHALLOW"]:
            os.environ.pop(key, None)
        os.environ["TREE_" + name] = "1"
        p = launch(stack, "skaks", override=work / "floor")
        for fen, row, ref in zip(positions, data, rows):
            row[name] = search(p, "fen " + fen, 12)
            if name == "BASE":
                assert all(row[name][k] == ref["base"][k] for k in ("nodes", "move"))
    print(
        name,
        "median raw ratio",
        median(x[name]["nodes"] / x["BASE"]["nodes"] for x in data),
        "changed",
        sum(x[name]["move"] != x["BASE"]["move"] for x in data),
    )
    (work / "floor.json").write_text(json.dumps(data, indent=2))
