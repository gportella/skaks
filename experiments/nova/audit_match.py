"""Flag zero-depth replies and time forfeits, excluding both colors as a pair."""

from collections import Counter, defaultdict
from pathlib import Path
import re
import sys
import chess.pgn


def audit(file):
    pairs = defaultdict(list)
    flagged = set()
    zeros = Counter()
    timeouts = Counter()
    with file.open() as f:
        while g := chess.pgn.read_game(f):
            assert not g.errors
            h = g.headers
            pair = h["Round"]
            result = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[h["Result"]]
            pairs[pair].append(result if h["White"] == "Nova" else 1 - result)
            if h["Termination"] == "time forfeit":
                flagged.add(pair)
                timeouts[h["White"] if not result else h["Black"]] += 1
            for i, n in enumerate(g.mainline()):
                if re.search(r"/0\s", n.comment):
                    zeros[h["Black" if i % 2 else "White"]] += 1
                    flagged.add(pair)
    print(file, "depth zero", zeros, "timeouts", timeouts)
    for label, valid in [("all", set(pairs)), ("unflagged", set(pairs) - flagged)]:
        scores = [p for k in valid if len(pairs[k]) == 2 for p in pairs[k]]
        print(label, len(scores), Counter(scores))


for path in sys.argv[1:]:
    audit(Path(path))
