"""Measure move choice and latency on the same positions across search designs."""

import argparse
import json
import os
import statistics
import time
from pathlib import Path

import chess
import chess.engine


def positions():
    with Path(__file__).with_name("positions.jsonl").open() as stream:
        for case in map(json.loads, stream):
            board = chess.Board()
            for move in case["moves"]:
                board.push_uci(move)
            yield case, board


def replay(engine, limit, threads):
    engine.configure({"Threads": threads, "Hash": 128 if limit.time else 16})
    for case, board in positions():
        game = object()
        if limit.time:
            # Clear the hash outside the timed interval, then warm the workers.
            engine.analyse(chess.Board(), chess.engine.Limit(depth=1), game=game)
        start = time.perf_counter()
        info = engine.analyse(board, limit, game=game)
        elapsed = (time.perf_counter() - start) * 1000
        move = info["pv"][0]
        if move not in board.legal_moves:
            raise RuntimeError(f"Illegal move in {case['id']}")
        yield {
            "id": case["id"],
            "move": move.uci(),
            "preferred": case["reference"],
            "played": case["played"],
            "depth": info["depth"],
            "ms": round(elapsed, 2),
        }


def compare(engine, left, right, nodes, output):
    engine.configure({"Threads": 1, "Hash": 16})

    def score(board, move):
        child = board.copy()
        child.push_uci(move)
        if child.is_game_over(claim_draw=True):
            return 100000 if child.is_checkmate() else 0
        info = engine.analyse(child, chess.engine.Limit(nodes=nodes), game=object())
        return info["score"].pov(board.turn).score(mate_score=100000)

    with left.open() as a, right.open() as b:
        for (case, board), x, y in zip(
            positions(), map(json.loads, a), map(json.loads, b), strict=True
        ):
            if case["id"] != x["id"] or x["id"] != y["id"]:
                raise ValueError("Replays must be in corpus order")
            choice = y["move"]
            if x["move"] != choice and score(board, x["move"]) > score(board, choice):
                choice = x["move"]
            row = dict(
                id=case["id"],
                move=choice,
                preferred=case["reference"],
                played=case["played"],
            )
            print(json.dumps(row), file=output)
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("LEFT", "RIGHT"))
    budget = parser.add_mutually_exclusive_group(required=True)
    budget.add_argument("--nodes", type=int)
    budget.add_argument("--ms", type=int)
    args = parser.parse_args()
    if args.threads < 1 or (args.nodes or args.ms or 0) <= 0:
        parser.error("Use a positive thread count and search budget")
    if (args.compare or args.nodes) and args.threads != 1:
        parser.error("Node limits use a single thread")
    if args.compare and not args.nodes:
        parser.error("--compare needs a node budget per child")
    cmd = [str(args.engine.resolve()), "--uci", "--no-polyglot"]
    env = dict(os.environ, SKAKS_UCI_LOG=os.devnull)
    with (
        chess.engine.SimpleEngine.popen_uci(cmd, env=env) as engine,
        args.output.open("x") as out,
    ):
        if args.compare:
            rows = list(compare(engine, *args.compare, args.nodes, out))
        else:
            limit = chess.engine.Limit(
                nodes=args.nodes, time=args.ms / 1000 if args.ms else None
            )
            rows = list(replay(engine, limit, args.threads))
            for row in rows:
                print(json.dumps(row), file=out)
            print("Mean depth", round(statistics.mean(row["depth"] for row in rows), 2))
    print("Positions", len(rows))
    print("Reference matches", sum(row["move"] == row["preferred"] for row in rows))
    print("Repeated moves", sum(row["move"] == row["played"] for row in rows))


if __name__ == "__main__":
    main()
