"""Cross-check finished Fastchess results against paired opening records."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

work = Path(__file__).resolve().parents[2] / "build/signals"


def check(path, trial="Skaks", seen=None):
    log = (path / "match.log").read_text()
    if "Finished match" not in log:
        print(path.name, "running")
        return
    pairs = defaultdict(dict)
    endings = Counter()
    scores = Counter()
    for chunk in (path / "games.pgn").read_text().split('[Event "')[1:]:
        tags = dict(re.findall(r'^\[(\w+) "([^"]*)"\]$', chunk, re.M))
        moves = chunk.split("\n\n", 1)[1].split("{book}")
        assert len(moves) == 17
        key = tags["Round"]
        white = tags["White"]
        assert white not in pairs[key]
        opening = " ".join(" ".join(moves[:-1]).split())
        points = {"1-0": 1, "1/2-1/2": 0.5, "0-1": 0}[tags["Result"]]
        pairs[key][white] = (
            opening,
            points if white == trial else 1 - points,
            tags["Termination"],
        )
    # Fastchess may leave an unpaired game in the file when SPRT stops.
    for pair in pairs.values():
        if len(pair) != 2:
            continue
        opening = pair[trial][0]
        assert opening == pair["Base"][0]
        if seen is not None:
            assert opening not in seen, (path, opening)
            seen.add(opening)
        for _, points, termination in pair.values():
            scores[points] += 1
            endings[termination] += 1
    wins, draws, losses = (scores[x] for x in (1, 0.5, 0))
    total = wins + draws + losses
    assert log.rsplit("Games: ", 1)[1].startswith(
        f"{total}, Wins: {wins}, Losses: {losses}, Draws: {draws},"
    )
    llr = re.findall(r"LLR: (-?[0-9.]+)", log)
    print(
        path.name,
        total // 2,
        "pairs",
        wins,
        draws,
        losses,
        f"{100 * (wins + draws / 2) / total:.2f}%",
        llr[-1] if llr else "-",
        dict(endings),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pruning", type=Path, help="Check a tune_pruning.py run")
    mode.add_argument("--lmr", type=Path, help="Check a tune_lmr.py run")
    args = parser.parse_args()
    if args.pruning:
        common = set()
        for log in sorted(args.pruning.glob("*/match.log")):
            if log.parent.name == "confirm":
                continue
            lines = set()
            check(log.parent, "Trial", lines)
            if lines:
                assert len(lines) == 60 and (not common or common == lines)
                common = lines
        if (args.pruning / "confirm/match.log").exists():
            check(args.pruning / "confirm", "Trial", common)
    elif args.lmr:
        seen = set()
        for folder in sorted(args.lmr.glob("step-*")) + [args.lmr / "confirm"]:
            if (folder / "match.log").exists():
                check(folder, "Trial", seen)
        print(len(seen), "unique paired lines in completed matches")
    else:
        for log in sorted(work.glob("*/match.log")):
            check(log.parent)
