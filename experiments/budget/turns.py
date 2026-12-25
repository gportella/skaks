"""When did both engines first report a sustained edge for the eventual winner?"""

from pathlib import Path
from statistics import median
import re
import sys

build = Path(__file__).resolve().parents[2] / "build"
for name in sys.argv[1:]:
    results = {"win": [], "loss": []}
    for game in (build / name / "games.pgn").read_text().split("[Event ")[1:]:
        tags = dict(re.findall(r'^\[(\w+) "([^"]*)"\]', game, re.M))
        if tags["Result"] not in ("1-0", "0-1") or game.split()[-1] != tags["Result"]:
            continue
        winner = "White" if tags["Result"] == "1-0" else "Black"
        outcome = "win" if tags[winner] == "Skaks" else "loss"
        assert game.count("{book}") == 16
        comments = re.findall(r"\{([^}]*)\}", game.split("{book}")[-1])
        run = 0
        for ply, comment in enumerate(comments):
            value = comment.split("/")[0]
            # Fastchess PGN scores are relative to the mover.
            try:
                score = float(value.replace("M", "1000"))
            except ValueError:
                run = 0
                continue
            if (ply % 2 == 0) != (winner == "White"):
                score = -score
            run = run + 1 if score >= 1 else 0
            if run == 6:
                results[outcome].append(1 + (ply - 5) // 2)
                break
        else:
            results[outcome].append(None)
    print(name)
    for outcome, values in results.items():
        valid = [v for v in values if v]
        print(
            outcome,
            len(values),
            "unclassified",
            len(values) - len(valid),
            "median",
            median(valid) if valid else "-",
            "cumulative by 10/20/30/40/60",
            *[sum(v <= n for v in valid) for n in (10, 20, 30, 40, 60)],
        )
