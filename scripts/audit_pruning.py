"""Audit Skaks pruning on PGN positions with python-chess.

Run with a stats-capable Skaks binary and a PGN of opening pairs. Each
JSONL row contains a fresh search or a sampled cold replay. Replays use
the original bound but lack the search path and TT. Disagreements are
investigation leads, not proof of an incorrect cutoff.
"""

import argparse
import collections
import json
import os
from pathlib import Path
import re
import subprocess

import chess.pgn


def positions(path, count):
    seen = set()
    with path.open() as games:
        while game := chess.pgn.read_game(games):
            moves = list(game.mainline())
            if len(moves) < 16:
                continue
            fen = moves[15].board().fen()
            if fen not in seen:
                yield fen
                seen.add(fen)
                if len(seen) == count:
                    return


def search(engine, variant, cases):
    env = dict(os.environ, SKAKS_UCI_LOG=os.devnull)
    for key in ("SCALE_RFP", "SCALE_SEE", "SEARCH_STATS", "SAMPLE_PRUNES"):
        env.pop("SKAKS_" + key, None)
    if variant in ("rfp", "see"):
        env["SKAKS_SCALE_" + variant.upper()] = "1"
    if variant == "audit":
        env.update(SKAKS_SEARCH_STATS="1", SKAKS_SAMPLE_PRUNES="1")
    with subprocess.Popen(
        [str(engine.resolve()), "--uci", "--no-polyglot"],
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
    ) as proc:

        def send(command):
            print(command, file=proc.stdin, flush=True)

        def until(prefix):
            for line in proc.stdout:
                if line.startswith(prefix):
                    return
            raise RuntimeError("Engine terminated before " + prefix)

        try:
            send("uci")
            until("uciok")
            send("setoption name Threads value 1")
            send("setoption name Hash value 16")
            for case in cases:
                row = dict(case, variant=variant)
                send("ucinewgame\nisready")
                until("readyok")
                send(f"position fen {case['fen']}\ngo depth {case['depth']}")
                for line in proc.stdout:
                    if line.startswith("[prune-sample]"):
                        _, d, bound, move, fen = line.strip().split(maxsplit=4)
                        row.setdefault("samples", []).append(
                            [int(d), int(bound), move, fen]
                        )
                    elif line.startswith("[search-stats]"):
                        row["stats"] = {
                            k: int(v)
                            for k, v in re.findall(r"(\w+)=(\d+)(?=\s|$)", line)
                        }
                    elif (
                        line.startswith("info depth ")
                        and " nodes " in line
                        and " score " in line
                    ):
                        fields = line.split()
                        row["nodes"] = int(fields[fields.index("nodes") + 1])
                        i = fields.index("score")
                        row["score"] = int(fields[i + 2])
                        if fields[i + 1] == "mate":
                            row["score"] = 100000 if row["score"] > 0 else -100000
                    elif line.startswith("bestmove "):
                        row["best"] = line.split()[1]
                        break
                if "best" not in row or "score" not in row:
                    raise RuntimeError(f"Incomplete search: {row}")
                yield row
        finally:
            if proc.poll() is None:
                send("quit")


def replays(rows, limit):
    counts = collections.Counter()
    seen = set()
    for row in rows:
        for depth, bound, move, fen in row.get("samples", []):
            rule = "rfp" if move == "-" else "see"
            if counts[rule] >= limit or (fen, move) in seen:
                continue
            board = chess.Board(fen)
            side = 1 if board.turn else -1
            if rule == "see":
                board.push_uci(move)
                depth -= 1
                if board.is_game_over():
                    continue
            counts[rule] += 1
            seen.add((fen, move))
            yield dict(
                fen=board.fen(),
                depth=depth,
                parent=fen,
                move=move,
                rule=rule,
                bound=bound * side,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("pgn", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--positions", type=int, default=20)
    parser.add_argument("--depth", type=int, default=9)
    parser.add_argument("--samples", type=int, default=500)
    args = parser.parse_args()
    if min(args.positions, args.depth) < 1 or args.samples < 0:
        parser.error(
            "Positions and depth must be positive, samples must be nonnegative"
        )
    if args.output.exists():
        parser.error("Choose an unused output path")
    cases = [dict(fen=f, depth=args.depth) for f in positions(args.pgn, args.positions)]
    if not cases:
        parser.error("No positions after 16 plies")
    with args.output.open("x") as out:
        baseline = None
        for variant in (["base"] if args.baseline else []) + ["audit", "rfp", "see"]:
            binary = args.baseline if variant == "base" else args.engine
            rows = list(search(binary, variant, cases))
            for row in rows:
                print(json.dumps(row), file=out)
            out.flush()
            results = [(r["nodes"], r["score"], r["best"]) for r in rows]
            if baseline is None:
                baseline = results
            if variant == "audit":
                if baseline != results:
                    raise RuntimeError("Instrumentation changed search results")
                if any("move_cutoffs" not in row.get("stats", {}) for row in rows):
                    raise RuntimeError("Engine lacks pruning diagnostics")
                audit = rows
                stats = collections.Counter()
                for row in rows:
                    stats.update(row["stats"])
                print(dict(stats), flush=True)
            print(
                variant,
                len(rows),
                sum(n for n, _, _ in results),
                "changed moves",
                sum(a[2] != b[2] for a, b in zip(baseline, results)),
                flush=True,
            )
        counts = collections.Counter()
        for row in search(args.engine, "replay", replays(audit, args.samples)):
            rfp = row["rule"] == "rfp"
            score = row["score"] if rfp else -row["score"]
            row["disagree"] = (score < row["bound"]) if rfp else (score >= row["bound"])
            counts[row["rule"], row["disagree"]] += 1
            print(json.dumps(row), file=out)
        print(counts)


if __name__ == "__main__":
    main()
