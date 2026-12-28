"""Require identical depth-screen outputs before interpreting wall-clock ratios."""

import json
import sys
from pathlib import Path
from statistics import median


def compare(path, control, candidate, held_out):
    rows = json.loads(path.read_text())
    reference = rows[control]
    trial = rows[candidate]
    if len(reference) != len(trial) or not 0 < held_out <= len(reference):
        raise ValueError("Check screen lengths and held-out position count")
    ratios = []
    for i, (a, b) in enumerate(zip(reference, trial), start=1):
        for key in ("move", "score", "nodes"):
            if a[key] != b[key]:
                raise ValueError(f"Position {i} {key} mismatch: {a[key]} vs {b[key]}")
        ratios.append(b["time"] / a["time"])
    print(f"{candidate} matches {control} on {len(ratios)} positions")
    print(
        f"Median time ratio {median(ratios):.3f}, last {held_out} positions {median(ratios[-held_out:]):.3f}"
    )


if __name__ == "__main__":
    compare(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]))
