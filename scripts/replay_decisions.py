"""Replay judge disagreements from audit_decisions.py at fixed depth.

A fresh FEN search is diagnostic. It cannot reproduce the original engine's
clock, repetition history or transposition table. Trace observations cover
only the root and the immediate replies, including retries.
"""

import argparse
import collections
import json
import os
from pathlib import Path
import subprocess

import chess.engine


def replay(engine, rows, depth, history):
    env = dict(
        os.environ,
        SKAKS_TRACE_DECISIONS="1",
        SKAKS_UCI_LOG=os.devnull,
        SKAKS_CUTOFF_HISTORY=str(int(history)),
        SKAKS_SCALE_RFP="0",
        SKAKS_SCALE_SEE="0",
    )
    with subprocess.Popen(
        [str(engine.resolve()), "--uci", "--no-polyglot"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    ) as proc:

        def send(s):
            print(s, file=proc.stdin, flush=True)

        def until(prefix):
            for line in proc.stdout:
                if line.startswith(prefix):
                    return
            raise RuntimeError("No " + prefix)

        try:
            send("uci")
            until("uciok")
            send("setoption name Threads value 1\nsetoption name Hash value 16")
            for row in rows:
                target = row["sf"]["pv"][0]
                played = row["played"]
                watched = {}
                for move in [target, played]:
                    replies = [
                        row[j]["children"][move]["pv"][:1] for j in ("sf", "reckless")
                    ]
                    if replies[0] and replies[0] == replies[1]:
                        watched[move] = replies[0][0]
                result = dict(
                    fen=row["fen"],
                    game=row["game"],
                    ply=row["ply"],
                    played=played,
                    target=target,
                    depth=depth,
                    history=history,
                    watched=watched,
                    gain=min(row[j]["gain"] for j in ("sf", "reckless")),
                    ranks=[],
                    iterations={},
                    events=[],
                )
                legal = {m.uci() for m in chess.Board(row["fen"]).legal_moves}
                send("ucinewgame\nisready")
                until("readyok")
                send(f"position fen {row['fen']}\ngo depth {depth}")
                for line in proc.stdout:
                    fields = line.split()
                    if line.startswith("[root-order]"):
                        order = fields[2:]
                        if set(order) != legal or len(order) != len(legal):
                            raise RuntimeError(
                                f"Move generation mismatch {row['fen']} {legal.symmetric_difference(order)}"
                            )
                        result["ranks"].append(
                            [int(fields[1]), order.index(target) + 1]
                        )
                    elif line.startswith("[decision]"):
                        _, ply, d, parent, move, kind, rank, *rest = fields
                        if (ply == "0" and move in (target, played)) or (
                            ply == "1" and watched.get(parent) == move
                        ):
                            event = dict(
                                parent=parent,
                                move=move,
                                depth=int(d),
                                kind=kind,
                                rank=int(rank),
                            )
                            if kind == "searched":
                                reduction, full, score = map(int, rest)
                                event.update(
                                    reduction=reduction,
                                    full=bool(full),
                                    score_white=score,
                                )
                            result["events"].append(event)
                    elif (
                        line.startswith("info depth ")
                        and "pv" in fields
                        and "nodes" in fields
                    ):
                        result["iterations"][fields[2]] = fields[fields.index("pv") + 1]
                        result["nodes"] = int(fields[fields.index("nodes") + 1])
                    elif line.startswith("bestmove "):
                        result["best"] = fields[1]
                        break
                if "best" not in result or not result["ranks"]:
                    raise RuntimeError(f"Missing trace for {row['fen']}")
                yield result
        finally:
            if proc.poll() is None:
                send("quit")


def child_depth(board, depth):
    """Match evaluate_move at the root, including CHECK_EXTENSION."""
    return depth - 1 + int(depth >= 2 and board.is_check())


def verify_choices(engine, rows, depth, history):
    """Cold-search both children separately to remove root move competition."""
    env = dict(
        os.environ,
        SKAKS_TRACE_DECISIONS="0",
        SKAKS_UCI_LOG=os.devnull,
        SKAKS_CUTOFF_HISTORY=str(int(history)),
        SKAKS_SCALE_RFP="0",
        SKAKS_SCALE_SEE="0",
    )
    with chess.engine.SimpleEngine.popen_uci(
        [str(engine.resolve()), "--uci", "--no-polyglot"], env=env
    ) as uci:
        uci.configure({"Threads": 1, "Hash": 16})
        for row in rows:
            if row["best"] != row["target"]:
                scores = {}
                row["child_depths"] = {}
                for move in [row["best"], row["target"]]:
                    board = chess.Board(row["fen"])
                    side = board.turn
                    board.push_uci(move)
                    limit = child_depth(board, depth)
                    row["child_depths"][move] = limit
                    if board.is_game_over():
                        scores[move] = 100000 if board.is_checkmate() else 0
                    else:
                        info = uci.analyse(
                            board, chess.engine.Limit(depth=limit), game=object()
                        )
                        scores[move] = info["score"].pov(side).score(mate_score=100000)
                row["child_scores"] = scores
                row["reversed"] = scores[row["target"]] > scores[row["best"]]
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--depth", type=int, default=8)
    parser.add_argument("--min-gain", type=int)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Independently re-search both children on disagreements",
    )
    args = parser.parse_args()
    if args.depth < 2:
        parser.error("Use a depth of at least two")
    with args.input.open() as stream:
        rows = [
            r
            for r in map(json.loads, stream)
            if "gain" in r["sf"]
            and (
                args.min_gain is None
                or min(r[j]["gain"] for j in ("sf", "reckless")) >= args.min_gain
            )
        ]
    with args.output.open("x") as out:
        for history in [False, True]:
            counts = collections.Counter()
            results = replay(args.engine, rows, args.depth, history)
            if args.verify:
                results = verify_choices(args.engine, results, args.depth, history)
            for r in results:
                if "reversed" in r:
                    counts["reversed"] += r["reversed"]
                counts["positions"] += 1
                counts["nodes"] += r["nodes"]
                counts["found"] += r["best"] == r["target"]
                counts["switched_away"] += (
                    r["best"] != r["target"] and r["target"] in r["iterations"].values()
                )
                print(json.dumps(r), file=out, flush=True)
            print("history" if history else "control", counts, flush=True)


if __name__ == "__main__":
    main()
