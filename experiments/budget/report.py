"""Summarize fastchess games by post-book phase, matching complete opening pairs."""

from collections import Counter, defaultdict
from pathlib import Path
import random
import re
from statistics import median, mean
import sys

build = Path(__file__).resolve().parents[2] / "build"


def interval(values):
    rng = random.Random(7731)
    draws = sorted(
        sum(rng.choices(values, k=len(values))) / len(values) for _ in range(10000)
    )
    return "%.1f [%.1f, %.1f]" % (mean(values), draws[250], draws[9749])


def report(path):
    pairs = defaultdict(dict)
    samples = defaultdict(list)
    endings = Counter()
    for game in path.read_text().split("[Event ")[1:]:
        tags = dict(re.findall(r'^\[(\w+) "([^"]*)"\]', game, re.M))
        if not game.split() or game.split()[-1] != tags.get("Result"):
            continue
        white = tags["White"] == "Skaks"
        assert white or tags["Black"] == "Skaks"
        score = {"1-0": 1, "1/2-1/2": 0.5, "0-1": 0}[tags["Result"]]
        book = game.split("{book}")
        assert len(book) == 17
        key = tuple(part.strip().split()[-1] for part in book[:-1])
        assert white not in pairs[key]
        pairs[key][white] = score if white else 1 - score
        endings[tags["Termination"]] += 1
        for i, comment in enumerate(re.findall(r"\{([^}]*)\}", book[-1])):
            m = re.search(r"/(\d+) ([0-9.]+)s, n=(\d+)(?:, sd=(\d+))?", comment)
            if m:
                side = tags["Black" if i % 2 else "White"]
                phase = next(n for n in (10, 20, 40, 60, 999) if i // 2 < n)
                samples[side, phase].append(
                    (int(m[1]), float(m[2]) * 1000, int(m[3]), int(m[4] or 0))
                )
    scores = {k: 50 * sum(v.values()) for k, v in pairs.items() if len(v) == 2}
    counts = Counter(s for k in scores for s in pairs[k].values())
    print(
        path.parent.name,
        endings,
        len(scores),
        "pairs WDL",
        counts[1],
        counts[0.5],
        counts[0],
        interval(list(scores.values())) if scores else "",
    )
    for (side, phase), rows in sorted(samples.items()):
        print(side, phase, len(rows), *[round(median(v), 1) for v in zip(*rows)])
    return scores


previous = None
for name in sys.argv[1:]:
    scores = report(build / name / "games.pgn")
    if previous:
        keys = scores.keys() & previous.keys()
        if keys:
            print(
                "change over",
                len(keys),
                "pairs",
                interval([scores[k] - previous[k] for k in sorted(keys)]),
            )
    previous = scores
