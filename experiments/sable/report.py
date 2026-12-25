"""Check color pairing and compare scores with a paired opening bootstrap."""

from collections import Counter, defaultdict
from pathlib import Path
import random
import statistics
import sys

import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"


def read(path):
    results = defaultdict(dict)
    counts = Counter()
    with (path / "games.pgn").open() as stream:
        while game := chess.pgn.read_game(stream):
            assert not game.errors
            assert game.headers["Termination"] in ("normal", "adjudication")
            assert game.headers["TimeControl"] == "1+0.01"
            opening = tuple(move.uci() for move in list(game.mainline_moves())[:16])
            assert len(opening) == 16
            white = game.headers["White"] == "Skaks"
            assert white or game.headers["Black"] == "Skaks"
            score = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[game.headers["Result"]]
            if not white:
                score = 1 - score
            assert white not in results[opening]
            results[opening][white] = score
            counts[score] += 1
    assert results and all(len(r) == 2 for r in results.values())
    print(path.name, "W/D/L", counts[1], counts[0.5], counts[0], end=" ")
    return {op: sum(r.values()) / 2 for op, r in results.items()}


def interval(scores):
    rng = random.Random(42)
    n = len(scores)
    boot = sorted(100 * sum(rng.choices(scores, k=n)) / n for _ in range(10000))
    return f"{100 * statistics.mean(scores):.1f} [{boot[250]:.1f}, {boot[9749]:.1f}]"


if __name__ == "__main__":
    seed = sys.argv[1]
    ref = build / f"chase/release-{seed}"
    if seed == "871254" and not ref.exists():
        ref = build / "sable-comparison/stable-games"
    baseline = read(ref)
    print("score %", interval(list(baseline.values())))
    for variant in sys.argv[2:]:
        data = read(build / f"chase/{variant}-{seed}")
        assert data.keys() == baseline.keys()
        print(
            "score %",
            interval(list(data.values())),
            "difference pp",
            interval([data[k] - baseline[k] for k in sorted(data)]),
        )
