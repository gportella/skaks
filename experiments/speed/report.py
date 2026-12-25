"""Report medians and bootstrap over positions to retain paired repeats."""

from pathlib import Path
from statistics import median
import csv
import random
from collections import defaultdict

work = Path(__file__).resolve().parents[2] / "build/speed"
with (work / "screen.csv").open() as stream:
    rows = list(csv.DictReader(stream))
for name in dict.fromkeys(r["name"] for r in rows):
    print(name)
    for depth in (1, 3, 5, 6, 8):
        sample = [r for r in rows if r["name"] == name and int(r["depth"]) == depth]
        print(
            depth,
            median(int(r["nodes"]) for r in sample),
            round(median(float(r["ms"]) for r in sample), 3),
        )
with (work / "final.csv").open() as stream:
    rows = list(csv.DictReader(stream))
for depth in (1, 3, 5, 6, 8):
    sample = [r for r in rows if int(r["depth"]) == depth]
    by_pos = defaultdict(list)
    for r in sample:
        by_pos[r["position"]].append(100 * (1 - float(r["trial"]) / float(r["base"])))
    assert len(by_pos) == 40 and all(len(v) == 4 for v in by_pos.values())
    pct = list(map(median, by_pos.values()))
    rng = random.Random(2439)
    draws = sorted(median(rng.choices(pct, k=len(pct))) for _ in range(10000))
    print(
        "paired",
        depth,
        *[round(median(float(r[c]) for r in sample), 3) for c in ["base", "trial"]],
        "saving",
        round(median(pct), 2),
        [round(draws[i], 2) for i in [250, 9749]],
    )
