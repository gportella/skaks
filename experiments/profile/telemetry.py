"""Count zero-depth replies in Fastchess move comments, excluding opening moves."""

from pathlib import Path
import re
from collections import Counter
from statistics import median

release = Path("build/ponder/releases/0.23.0")
for name in ("old", "recent", "sable", "sable-single"):
    path = release / name / "games.pgn"
    if not path.exists():
        continue
    counts = Counter()
    times = []
    for game in path.read_text().split('[Event "')[1:]:
        if not game.strip().endswith(("0-1", "1-0", "1/2-1/2")):
            continue
        white = '[White "Skaks"]' in game
        body = game.split("{book}")[-1]
        affected = False
        for i, comment in enumerate(re.findall(r"\{([^}]*)\}", body)):
            info = re.search(r"/(\d+) ([0-9.]+)s, n=(\d+)", comment)
            if info is None:
                continue
            side = "Skaks" if (i % 2 == 0) == white else "Base"
            counts[side] += 1
            if int(info[1]) == 0 and int(info[3]) == 0:
                counts[side + " zero"] += 1
                if side == "Base":
                    affected = True
                    times.append(1000 * float(info[2]))
        counts["games"] += 1
        counts["affected"] += affected
    print(
        name,
        dict(counts),
        "median ms for zero-depth opponent replies",
        median(times) if times else "-",
    )
