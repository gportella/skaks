"""Descriptive sensitivity check only. Never recalculate SPRT on selected pairs."""

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

for path in map(Path, sys.argv[1:]):
    pairs = defaultdict(dict)
    for game in path.read_text().split("[Event ")[1:]:
        tags = dict(re.findall(r'^\[(\w+) "([^"]+)"\]', game, re.M))
        white = tags["White"] == "Skaks"
        score = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[tags["Result"]]
        pairs[tags["Round"]][white] = (
            score if white else 1 - score,
            tags["Termination"] == "time forfeit",
        )
    finished = [pair for pair in pairs.values() if len(pair) == 2]
    print(path, Counter(row for pair in finished for row in pair.values()))
    scores = [
        p
        for pair in finished
        if not any(t for _, t in pair.values())
        for p, _ in pair.values()
    ]
    print(
        "pairs without forfeits",
        len(scores) // 2,
        Counter(scores),
        sum(scores) / len(scores) if scores else None,
    )
