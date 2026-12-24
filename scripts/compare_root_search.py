"""Pair root-search experiments on the same positions and print CSV to stdout.

Example: python scripts/compare_root_search.py build/negamax/src/skaks \
    --variant both --nodes 20000 > comparison.csv
"""

import argparse
import csv
import os
import re
import statistics
import sys
from contextlib import ExitStack
from pathlib import Path

import chess
import chess.engine


ORDER = "SKAKS_ROOT_ORDER"
LMR = "SKAKS_ROOT_LMR"
CHECKS = "SKAKS_PRIORITIZE_CHECKS"
PROTECT = "SKAKS_PROTECT_FORCING_CAPTURES"
HISTORY = "SKAKS_CUTOFF_HISTORY"
VARIANTS = {
    "base": (),
    "tactical": (ORDER, CHECKS, PROTECT),
    "checks": (ORDER, CHECKS),
    "order": (ORDER,),
    "lmr": (LMR,),
    "both": (ORDER, LMR),
    "forcing": (ORDER, LMR, CHECKS),
    "history": (HISTORY,),
    "forcing-history": (ORDER, LMR, CHECKS, HISTORY),
    "pv": (ORDER, LMR, CHECKS, HISTORY),
}


def positions(path):
    with path.open() as stream:
        if path.suffix.lower() == ".epd":
            for index, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                board = chess.Board()
                # ERET uses commas between alternatives in some move lists.
                line = re.sub(
                    r"\b(?:bm|am) [^;]+", lambda m: m.group().replace(",", " "), line
                )
                ops = board.set_epd(line)
                if "bm" in ops:
                    targets = ops["bm"]
                elif "am" in ops:
                    targets = set(board.legal_moves).difference(ops["am"])
                else:
                    raise ValueError(f"{path} line {index} needs bm or am")
                yield ops.get("id", index), board, targets
        else:
            for row in csv.DictReader(stream):
                board = chess.Board(row["FEN"])
                setup, target, *_ = row["Moves"].split()
                board.push_uci(setup)
                yield row["PuzzleId"], board, [board.parse_uci(target)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("--baseline", choices=VARIANTS, default="base")
    parser.add_argument("--variant", choices=VARIANTS, default="both")
    parser.add_argument(
        "--suite", type=Path, default=Path("validation_puzzles/puzzles.csv")
    )
    parser.add_argument("--limit", type=int)
    budget = parser.add_mutually_exclusive_group(required=True)
    budget.add_argument("--nodes", type=int)
    budget.add_argument("--depth", type=int)
    budget.add_argument("--ms", type=int)
    args = parser.parse_args()
    if args.baseline == args.variant:
        parser.error("select two different variants")
    if any(
        v is not None and v <= 0 for v in (args.limit, args.nodes, args.depth, args.ms)
    ):
        parser.error("budgets and position counts must be positive")
    limit = chess.engine.Limit(
        nodes=args.nodes, depth=args.depth, time=args.ms / 1000 if args.ms else None
    )
    output = csv.writer(sys.stdout)
    fields = ("move", "correct", "depth", "nodes")
    output.writerow(
        ["id"] + [f"{v}_{f}" for v in (args.baseline, args.variant) for f in fields]
    )
    ratios = []
    gains = losses = solved = 0
    with ExitStack() as stack:
        engines = []
        for variant in (args.baseline, args.variant):
            env = {k: v for k, v in os.environ.items() if not k.startswith("SKAKS_")}
            env["SKAKS_UCI_LOG"] = os.devnull
            # Keep the baseline independent of engine defaults.
            env.update({ORDER: "0", CHECKS: "0", PROTECT: "0"})
            env.update({flag: "1" for flag in VARIANTS[variant]})
            engine = stack.enter_context(
                chess.engine.SimpleEngine.popen_uci(
                    [str(args.engine.resolve()), "--uci", "--no-polyglot"], env=env
                )
            )
            options = {"Threads": 1, "Hash": 16}
            if variant == "pv":
                options["lmr_pv_offset"] = "1.5"
            engine.configure(options)
            engines.append(engine)

        for i, (name, board, targets) in enumerate(positions(args.suite)):
            pair = {}
            for j in (i % 2, 1 - i % 2):
                info = engines[j].analyse(board, limit, game=object())
                move = info["pv"][0]
                pair[j] = (move.uci(), move in targets, info["depth"], info["nodes"])
            base, trial = pair[0], pair[1]
            output.writerow([name, *base, *trial])
            solved += base[1]
            gains += trial[1] and not base[1]
            losses += base[1] and not trial[1]
            ratios.append(trial[3] / base[3])
            if len(ratios) == args.limit:
                break
    if not ratios:
        parser.error("suite contains no positions")
    print(
        f"{len(ratios)} positions, {solved} baseline hits, "
        f"{solved + gains - losses} candidate hits (+{gains} -{losses})",
        file=sys.stderr,
    )
    if args.depth:
        print(
            f"Median paired node ratio {statistics.median(ratios):.3f}", file=sys.stderr
        )


if __name__ == "__main__":
    main()
