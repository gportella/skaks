"""Reconcile both colors and compare completed pairs to the Fastchess report."""

from collections import Counter, defaultdict
from pathlib import Path
import re
import sys
from statistics import mean, stdev
from math import sqrt
import chess.pgn


def games(path):
    with path.open() as f:
        while g := chess.pgn.read_game(f):
            assert not g.errors
            yield g


folder = Path(sys.argv[1])
openings = [tuple(g.mainline_moves())[:16] for g in games(Path(sys.argv[2]))]
reference = sys.argv[3] if len(sys.argv) > 3 else "Release"
candidate = sys.argv[4] if len(sys.argv) > 4 else "Nova"
assert candidate != reference
pairs = defaultdict(dict)
terminations = Counter()
for g in games(folder / "games.pgn"):
    h = g.headers
    n = int(h["Round"])
    assert tuple(g.mainline_moves())[:16] == openings[n - 1]
    assert {h["White"], h["Black"]} == {candidate, reference}
    white = h["White"] == candidate
    assert white not in pairs[n]
    terminations[h["Termination"]] += 1
    pts = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[h["Result"]]
    pairs[n][white] = pts if white else 1 - pts
counts = Counter(
    score for pair in pairs.values() if len(pair) == 2 for score in pair.values()
)
log = (folder / "match.log").read_text()
assert "Finished match" in log
last = re.findall(r"Games: (\d+), Wins: (\d+), Losses: (\d+), Draws: (\d+)", log)[-1]
assert tuple(map(int, last)) == (
    sum(counts.values()),
    counts[1],
    counts[0],
    counts[0.5],
)
print(counts, terminations)

# Colors from the same opening are correlated. Treat a pair as one observation.
scores = [sum(pair.values()) / 2 for pair in pairs.values() if len(pair) == 2]
if len(scores) >= 2:
    half_width = 1.96 * stdev(scores) / sqrt(len(scores))
    print(
        f"{len(scores)} pairs, score {mean(scores):.2%}, approximate 95% margin ±{half_width:.2%}"
    )
