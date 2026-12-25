"""Count local reversals by search context, including repeated positions."""

import csv
import sys
from collections import defaultdict
from statistics import median

for path in sys.argv[1:]:
    results = defaultdict(list)
    for r in csv.DictReader(open(path)):
        hit = int(r["score"]) > int(r["alpha"])
        assert hit == bool(int(r["raised"]))
        if r["kind"] == "see":
            group = "equal" if int(r["see"]) == 0 else "negative"
        else:
            group = "cut quiet" if int(r["cut"]) else "other quiet"
        categories = [group, group + (" check" if int(r["check"]) else " no-check")]
        if group == "equal":
            categories.append(group + (" second" if int(r["rank"]) == 2 else " later"))
            categories.append(group + (" cut" if int(r["cut"]) else " other"))
            categories.append(
                group + (" depth 1" if int(r["depth"]) == 1 else " deeper")
            )
        for k in categories:
            results[k].append((hit, int(r["cost"]), r["fen"], (r["key"], r["move"])))
    for k, data in sorted(results.items()):
        changed = [d for d in data if d[0]]
        print(
            k,
            len(changed),
            "/",
            len(data),
            "roots",
            len(set(d[2] for d in changed)),
            "unique reversals",
            len(set(d[3] for d in changed)),
            "median cost",
            median(d[1] for d in data),
        )
