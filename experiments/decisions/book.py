"""Verify the sequential test and reserve unseen opening positions for clock play."""

from collections import defaultdict, Counter
from pathlib import Path
import re
import sys
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
work = build / "decisions"
cut = "--cutquiet" in sys.argv
prefix = "cutquiet" if cut else "first"
screen = work / "cutquiet-12000" if cut else build / "budget/first-base-12000"
clock = "cutquiet-clock.pgn" if cut else "clock.pgn"


def games(path):
    with path.open() as stream:
        while g := chess.pgn.read_game(stream):
            assert not g.errors
            pos = list(g.mainline())[15].board()
            yield pos.board_fen(), g


excluded = {pos for pos, g in games(screen / "games.pgn")}
assert len(excluded) == 50
pairs = defaultdict(dict)
for pos, g in games(work / f"{prefix}-confirm/games.pgn"):
    assert pos not in excluded
    white = g.headers["White"] == "Skaks"
    assert white not in pairs[pos]
    score = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[g.headers["Result"]]
    pairs[pos][white] = score if white else 1 - score
counts = Counter(
    score for pair in pairs.values() if len(pair) == 2 for score in pair.values()
)
print(
    "paired WDL",
    counts[1],
    counts[0.5],
    counts[0],
    "singletons",
    sum(len(p) == 1 for p in pairs.values()),
)
matches = re.findall(
    r"Games: (\d+), Wins: (\d+), Losses: (\d+), Draws: (\d+)",
    (work / f"{prefix}-confirm/match.log").read_text(),
)
assert (sum(counts.values()), counts[1], counts[0], counts[0.5]) == tuple(
    map(int, matches[-1])
)
excluded.update(pairs)
with (work / clock).open("w") as stream:
    for pos, g in games(build / "budget/confirm.pgn"):
        if pos not in excluded:
            print(g, file=stream, end="\n\n")
            excluded.add(pos)
