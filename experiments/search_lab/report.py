"""Summarize paired results. Bootstrap whole positions, never individual nodes."""

import json
from pathlib import Path
import numpy as np

work = Path(__file__).resolve().parents[2] / "build/lab/test"


def read(mode):
    rows = list(map(json.loads, (work / f"{mode}.jsonl").read_text().splitlines()))
    assert len(rows) == 80, mode
    return (np.array([r[i] for r in rows]) for i in range(4))


ref, depths, _, _ = read("collect")
assert min(depths) == 10
base, _, cost, _ = read("base")
idx = np.random.default_rng(42).integers(0, len(base), size=(5000, len(base)))
print("mode, nodes, relative %, paired 95% interval, changed, agreement, gained, lost")
for mode in (
    "base",
    "oracle",
    "internal",
    "cached",
    "missing",
    "quiet",
    "policy",
    "risk",
    "unstable",
):
    moves, depth, nodes, _ = read(mode)
    assert np.all(depth == 7)
    ratio = nodes[idx].sum(1) / cost[idx].sum(1)
    lo, hi = np.quantile(ratio, [0.025, 0.975])
    changed = moves != base
    print(
        mode,
        nodes.sum(),
        round(100 * nodes.sum() / cost.sum(), 2),
        f"[{100 * lo:.1f}, {100 * hi:.1f}]",
        changed.sum(),
        (moves == ref).sum(),
        ((moves == ref) & changed).sum(),
        ((base == ref) & changed).sum(),
    )
