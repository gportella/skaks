"""Verify game pairs and compare first-20-move search statistics."""

from collections import Counter, defaultdict
from pathlib import Path
import random
import re
import statistics
import sys
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
work = build / "drive"


def games(path):
    pairs = defaultdict(dict)
    forfeits = set()
    counts = Counter()
    endings = Counter()
    depth, nodes, seconds = [], [], []
    # Fastchess can log an unmatched game while stopping the SPRT.
    rounds = Counter()
    if path.name == "combined-games":
        with (path / "games.pgn").open() as f:
            while headers := chess.pgn.read_headers(f):
                rounds[headers["Round"]] += 1
    with (path / "games.pgn").open() as stream:
        while game := chess.pgn.read_game(stream):
            assert not game.errors
            if rounds and rounds[game.headers["Round"]] == 1:
                print("Excluded unmatched game in round", game.headers["Round"])
                continue
            line = list(game.mainline())
            opening = tuple(n.move.uci() for n in line[:16])
            assert len(opening) == 16
            white = game.headers["White"] == "Skaks"
            assert white or game.headers["Black"] == "Skaks"
            endings[game.headers.get("Termination")] += 1
            points = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[game.headers["Result"]]
            if not white:
                points = 1 - points
            assert white not in pairs[opening]
            if game.headers.get("Termination") == "time forfeit":
                forfeits.add(opening)
            counts[points] += 1
            pairs[opening][white] = points
            for n in line[16 + int(not white) : 56 : 2]:
                m = re.search(r"/(\d+) ([0-9.]+)s, n=(\d+)", n.comment)
                if m:
                    depth.append(int(m[1]))
                    seconds.append(float(m[2]))
                    nodes.append(int(m[3]))
    if path.name == "combined-games":
        log = (path / "match.log").read_text()
        totals = re.findall(
            r"Games: (\d+), Wins: (\d+), Losses: (\d+), Draws: (\d+)", log
        )
        assert tuple(map(int, totals[-1])) == (
            2 * len(pairs),
            counts[1],
            counts[0],
            counts[0.5],
        )
    assert pairs and all(len(scores) == 2 for scores in pairs.values())
    print(
        path.name,
        "W/D/L",
        counts[1],
        counts[0.5],
        counts[0],
        dict(endings),
        "median depth",
        statistics.median(depth),
        "nps",
        round(sum(nodes) / sum(seconds)),
    )
    if forfeits:
        clean = [x for k, r in pairs.items() if k not in forfeits for x in r.values()]
        print(
            "Excluding both colors for forfeits",
            len(clean),
            "games",
            100 * statistics.mean(clean) if clean else "no complete pairs",
        )
    return {k: sum(scores.values()) / 2 for k, scores in pairs.items()}


def interval(values):
    rng = random.Random(926)
    n = len(values)
    sample = sorted(sum(rng.choices(values, k=n)) / n for _ in range(10000))
    return [
        round(100 * x, 2) for x in (statistics.mean(values), sample[250], sample[9749])
    ]


if __name__ == "__main__":
    baseline = games(build / "sable-comparison/stable-games")
    print("score %", interval(list(baseline.values())))
    if any(
        n in ("tuned-nodes", "current-nodes", "combined-nodes") for n in sys.argv[1:]
    ):
        fixed = games(work / "release-nodes")
        assert fixed.keys() == baseline.keys()
        print("score %", interval(list(fixed.values())))
    for name in sys.argv[1:]:
        data = games(work / name)
        print("score %", interval(list(data.values())))
        if name.endswith("-sable"):
            assert data.keys() == baseline.keys()
            print("change pp", interval([data[k] - baseline[k] for k in sorted(data)]))
        if name in ("tuned-nodes", "current-nodes", "combined-nodes"):
            assert data.keys() == fixed.keys()
            print("change pp", interval([data[k] - fixed[k] for k in sorted(data)]))
        if name.endswith("-confirm"):
            assert data.keys().isdisjoint(baseline)
            assert data.keys().isdisjoint(games(work / "tuned-release"))
