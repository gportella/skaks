"""Pick one follow-up by match score, breaking ties on fixed-depth work."""

import json
from pathlib import Path
from statistics import median

work = Path("build/stride")
cost = json.loads((work / "cost.json").read_text())
eligible = []
for name in ("budget", "forcing", "adaptive", "trend", "protect"):
    path = work / f"screen-{name}-reduced"
    assert "Finished match" in (path / "match.log").read_text()
    stats = json.loads((path / "match.json").read_text())["stats"]["Skaks vs Base"]
    games = sum(stats[k] for k in ("wins", "draws", "losses"))
    assert games == 128
    pct = 100 * (stats["wins"] + stats["draws"] / 2) / games
    ratio = median(
        x["nodes"] / y["nodes"]
        for x, y in zip(cost[name], cost["reduced"], strict=True)
    )
    if pct >= 53 or (pct >= 50 and ratio <= 0.90):
        eligible.append((pct, -ratio, name))
if eligible:
    print(max(eligible)[2])
